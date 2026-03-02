"""WeakPoint/SuggestedTestCase → GenerationRequest 매핑 로직.

M3로부터 수신된 피드백 데이터를 M1 생성 요청으로 변환한다.
priority 기반 건수 조정, 중복 area 합산을 수행한다.

사용 규칙:
    - modules/m3/ 직접 import 금지 (core/ 경유만)
    - WeakPoint, SuggestedTestCase는 core/schemas/optimization_result.py에서 import
"""

from __future__ import annotations

from uuid import UUID

from core.schemas.optimization_result import SuggestedTestCase, WeakPoint
from core.schemas.test_case import TestType
from modules.m1.schemas import FeedbackGenerationRequest, GenerationRequest


def _determine_priority(wp: WeakPoint) -> str:
    """WeakPoint의 current_score와 target_score 차이로 priority를 판단한다.

    Args:
        wp: WeakPoint 인스턴스.

    Returns:
        "high", "medium", "low" 중 하나.
    """
    gap = wp.target_score - wp.current_score
    if gap >= 0.4:
        return "high"
    elif gap >= 0.15:
        return "medium"
    else:
        return "low"


def _calc_num_questions(priority: str, base: int) -> int:
    """priority에 따라 생성 건수를 조정한다.

    Args:
        priority: "high", "medium", "low".
        base: 기본 생성 건수.

    Returns:
        조정된 생성 건수.
    """
    if priority == "high":
        return base * 2
    elif priority == "medium":
        return base
    else:  # low
        return max(int(base * 0.5), 5)


class FeedbackMapper:
    """WeakPoint/SuggestedTestCase → GenerationRequest 매퍼.

    M3 피드백 데이터를 M1 생성 요청으로 변환한다.
    같은 area(domain)의 요청은 합산하여 하나의 GenerationRequest로 생성한다.
    """

    def map_weak_points(
        self,
        weak_points: list[WeakPoint],
        template_id: UUID,
        seed_data_path: str,
        base_num: int,
    ) -> list[GenerationRequest]:
        """WeakPoint 목록을 GenerationRequest 목록으로 매핑한다.

        Args:
            weak_points: 약점 목록.
            template_id: 사용할 템플릿 ID.
            seed_data_path: 시드 데이터 S3 경로.
            base_num: 기본 생성 건수.

        Returns:
            GenerationRequest 목록.
        """
        if not weak_points:
            return []

        results: list[GenerationRequest] = []
        for wp in weak_points:
            priority = _determine_priority(wp)
            num_q = _calc_num_questions(priority, base_num)

            domain_desc = (
                f"{wp.metric_name} 개선을 위한 {wp.area} 관련 테스트케이스 생성. "
                f"현재: {wp.current_score:.2f}, 목표: {wp.target_score:.2f}"
            )

            results.append(
                GenerationRequest(
                    template_id=template_id,
                    test_type=TestType.TESTING,
                    num_questions=num_q,
                    domain=wp.area,
                    domain_description=domain_desc,
                    seed_data_path=seed_data_path,
                )
            )

        return results

    def map_suggestions(
        self,
        suggestions: list[SuggestedTestCase],
        template_id: UUID,
        seed_data_path: str,
        base_num: int,
    ) -> list[GenerationRequest]:
        """SuggestedTestCase 목록을 GenerationRequest 목록으로 매핑한다.

        Args:
            suggestions: 제안 테스트케이스 목록.
            template_id: 사용할 템플릿 ID.
            seed_data_path: 시드 데이터 S3 경로.
            base_num: 기본 생성 건수.

        Returns:
            GenerationRequest 목록.
        """
        if not suggestions:
            return []

        results: list[GenerationRequest] = []
        for stc in suggestions:
            num_q = _calc_num_questions(stc.priority, base_num)

            domain_desc = f"{stc.test_type}: {stc.description}"

            results.append(
                GenerationRequest(
                    template_id=template_id,
                    test_type=TestType.TESTING,
                    num_questions=num_q,
                    domain=stc.focus_area,
                    domain_description=domain_desc,
                    seed_data_path=seed_data_path,
                )
            )

        return results

    def map_all(
        self,
        request: FeedbackGenerationRequest,
    ) -> list[GenerationRequest]:
        """WeakPoint + SuggestedTestCase를 모두 매핑하고 중복 area를 합산한다.

        같은 domain(area)의 요청은 하나로 합산한다:
        - num_questions: 합산
        - domain_description: 개행으로 합침

        Args:
            request: 피드백 생성 요청.

        Returns:
            중복 제거/합산된 GenerationRequest 목록.
        """
        wp_requests = self.map_weak_points(
            request.weak_points,
            request.template_id,
            request.seed_data_path,
            request.base_num_questions,
        )
        sg_requests = self.map_suggestions(
            request.suggested_testcases,
            request.template_id,
            request.seed_data_path,
            request.base_num_questions,
        )

        all_requests = wp_requests + sg_requests

        if not all_requests:
            return []

        # 같은 domain별로 합산
        merged: dict[str, GenerationRequest] = {}
        for req in all_requests:
            domain_key = req.domain or ""
            if domain_key in merged:
                existing = merged[domain_key]
                # num_questions 합산
                new_num = existing.num_questions + req.num_questions
                # domain_description 합침
                new_desc = f"{existing.domain_description}\n{req.domain_description}"
                merged[domain_key] = GenerationRequest(
                    template_id=existing.template_id,
                    test_type=existing.test_type,
                    num_questions=min(new_num, 1000),  # GenerationRequest 상한 준수
                    domain=existing.domain,
                    domain_description=new_desc,
                    seed_data_path=existing.seed_data_path,
                )
            else:
                merged[domain_key] = req

        return list(merged.values())
