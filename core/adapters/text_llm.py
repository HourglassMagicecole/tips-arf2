"""단문 생성용 LLM 어댑터 — system+user를 넣고 텍스트를 받는다.

M3 변형 제안기가 쓴다 (판정이 아니라 생성이므로 KolasJudge와 분리).
openai SDK는 이 어댑터에만 가둔다 (ADR-005). modules/에서는 주입받아 쓴다.
"""

from __future__ import annotations

import os
import time

import structlog
from openai import OpenAI

logger = structlog.get_logger(__name__)

# 제안 생성 모델. 판정이 아니라서 자기 채점 제약과 무관하다 — 품질 좋은 모델을 쓴다.
M3_SUGGESTER_MODEL = os.getenv("M3_SUGGESTER_MODEL", "gpt-5.6-terra")
M3_SUGGESTER_EFFORT = os.getenv("M3_SUGGESTER_EFFORT", "medium")
# 재검토 추천기 — 평가 대상(luna)·채점기(terra)와 다른 제3의 모델로 두어 성향 공유를 끊는다
M3_REVIEW_RECOMMENDER_MODEL = os.getenv("M3_REVIEW_RECOMMENDER_MODEL", "gpt-5.6-sol")
M3_REVIEW_RECOMMENDER_EFFORT = os.getenv("M3_REVIEW_RECOMMENDER_EFFORT", "medium")
# ── M1 (설정 키는 모듈 접두를 지킨다 — 09-07 정리) ──────────────────────────
# 회차 시나리오 생성·계획 상황 힌트. 판정(terra)과 다르게 둔다(PLAN_m1-m2-link §8.2 '자기 글 관대 편향 회피').
M1_SCENARIO_MODEL = os.getenv("M1_SCENARIO_MODEL", "gpt-5.6-luna")
M1_SCENARIO_EFFORT = os.getenv("M1_SCENARIO_EFFORT", "none")
# 시스템 판정(시나리오 판정). 모델은 M2 채점기와 같은 terra지만 키는 M1 것. 추론 low — 실측(09-05): none이면
# '문서에 없는 내용' 항목이 5회 중 2회 뒤집힘, low면 5회 모두 같고 시간은 그대로(2.4초/건).
M1_JUDGE_MODEL = os.getenv("M1_JUDGE_MODEL", "gpt-5.6-terra")
M1_JUDGE_EFFORT = os.getenv("M1_JUDGE_EFFORT", "low")
# 회차 판정 추천(전문가 보조). 대상(luna)·판정기(terra)와 다른 제3 모델 — 추천을 그대로 승인해도 F1이 '같은 모델끼리'가 안 되게
M1_RECOMMENDER_MODEL = os.getenv("M1_RECOMMENDER_MODEL", "gpt-5.6-sol")
M1_RECOMMENDER_EFFORT = os.getenv("M1_RECOMMENDER_EFFORT", "medium")


class TextLLMClient:
    """chat.completions 한 번 호출의 얇은 래퍼."""

    def __init__(
        self,
        model: str = M3_SUGGESTER_MODEL,
        reasoning_effort: str = M3_SUGGESTER_EFFORT,
        *,
        timeout: float = 120.0,
        client: OpenAI | None = None,
    ) -> None:
        self.model = model
        self.reasoning_effort = reasoning_effort
        self._timeout = timeout
        self._client = client
        self.context: dict = {}  # 로그 상관용(round_id·axis 등). 호출자가 채운다

    def complete(self, system: str, user: str) -> str:
        """LLM 한 번 호출. 시작·끝을 구조화 로그로 남긴다(M2 채점기의 kolas_llm_call_*와 같은 꼴) —
        1-1 계측(건당 300ms, LLM 제외)을 로그만으로 따질 수 있어야 한다."""
        if self._client is None:
            self._client = OpenAI(timeout=self._timeout, max_retries=2)
        request: dict = {
            "model": self.model,
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
        }
        if self.reasoning_effort:
            request["reasoning_effort"] = self.reasoning_effort
        logger.info(
            "m1_llm_call_start",
            model=self.model,
            reasoning_effort=self.reasoning_effort or None,
            prompt_chars=len(system) + len(user),
            **self.context,
        )
        started = time.time()
        status_code: int | None = None
        error: str | None = None
        usage = None
        try:
            response = self._client.chat.completions.create(**request)
            status_code = 200
            usage = getattr(response, "usage", None)
            return response.choices[0].message.content or ""
        except Exception as e:
            status_code = getattr(e, "status_code", None)
            error = str(e)
            raise
        finally:
            logger.info(
                "m1_llm_call_end",
                model=self.model,
                reasoning_effort=self.reasoning_effort or None,
                status_code=status_code,
                error=error,
                duration_ms=round((time.time() - started) * 1000, 1),
                input_tokens=getattr(usage, "prompt_tokens", None),
                output_tokens=getattr(usage, "completion_tokens", None),
                reasoning_tokens=getattr(getattr(usage, "completion_tokens_details", None), "reasoning_tokens", None),
                **self.context,
            )

    def complete_timed(self, system: str, user: str) -> tuple[str, float, float]:
        """(본문, 시작, 끝). 시작·끝은 time.monotonic — 1-1 계측이 LLM 구간을 뺄 때 쓴다."""
        started = time.monotonic()
        text = self.complete(system, user)
        return text, started, time.monotonic()
