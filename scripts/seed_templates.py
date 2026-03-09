"""기본 템플릿 시드 데이터 스크립트.

3개 Agent 유형(역량진단, 상담, 학습멘토) = 3개 기본 템플릿을 DB에 삽입한다.

실행: python scripts/seed_templates.py
중복 실행 안전: agent_type으로 중복 확인 후 스킵.
"""

import asyncio
import sys
from pathlib import Path

# 프로젝트 루트를 Python 경로에 추가
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))


SEED_TEMPLATES: list[dict] = [
    # === 역량진단 (통합) ===
    {
        "agent_type": "역량진단",
        "parameters": {
            "default_qa_count": 50,
            "difficulty_distribution": {"easy": 0.3, "medium": 0.4, "hard": 0.3},
            "language": "ko",
        },
        "is_default": True,
    },
    # === 상담 (통합) ===
    {
        "agent_type": "상담",
        "parameters": {
            "default_qa_count": 50,
            "difficulty_distribution": {"easy": 0.3, "medium": 0.4, "hard": 0.3},
            "language": "ko",
        },
        "is_default": True,
    },
    # === 학습멘토 (통합) ===
    {
        "agent_type": "학습멘토",
        "parameters": {
            "default_qa_count": 50,
            "difficulty_distribution": {"easy": 0.3, "medium": 0.4, "hard": 0.3},
            "language": "ko",
        },
        "is_default": True,
    },
]


async def remove_legacy_templates() -> int:
    """DB에서 레거시 기본 템플릿을 삭제한다.

    기존 기본 템플릿을 전부 삭제하고 재삽입 방식으로 변경.
    is_default=True인 기존 템플릿을 모두 삭제한다.

    Returns:
        삭제된 템플릿 수.
    """
    from sqlalchemy import delete

    from core.database import get_async_session
    from core.models.template import Template

    removed = 0
    async for session in get_async_session():
        stmt = delete(Template).where(
            Template.is_default.is_(True),
        )
        result = await session.execute(stmt)
        removed = result.rowcount
        await session.commit()

    return removed


async def seed_templates() -> tuple[int, int]:
    """기본 템플릿을 DB에 삽입한다.

    중복 실행 안전: agent_type으로 중복 확인 후 스킵.

    Returns:
        (inserted_count, skipped_count) 튜플.
    """
    from sqlalchemy import select
    from sqlalchemy.ext.asyncio import AsyncSession

    from core.database import get_async_session
    from core.models.template import Template

    inserted = 0
    skipped = 0

    async for session in get_async_session():
        session: AsyncSession
        for tmpl_data in SEED_TEMPLATES:
            # 중복 확인: agent_type
            stmt = select(Template).where(
                Template.agent_type == tmpl_data["agent_type"],
            )
            result = await session.execute(stmt)
            existing = result.scalars().first()

            if existing is not None:
                skipped += 1
                continue

            template = Template(
                agent_type=tmpl_data["agent_type"],
                parameters=tmpl_data["parameters"],
                is_default=tmpl_data["is_default"],
            )
            session.add(template)
            inserted += 1

        await session.commit()

    return inserted, skipped


def main() -> None:
    """메인 실행 함수."""
    from core.config import Settings
    from core.database import init_db

    async def _run_all() -> None:
        removed = await remove_legacy_templates()
        if removed > 0:
            print(f"레거시 템플릿 {removed}건 삭제")

        inserted, skipped = await seed_templates()
        print(f"시드 데이터 삽입 완료: {inserted}건 삽입, {skipped}건 스킵")

    settings = Settings()
    init_db(settings.database_url)
    asyncio.run(_run_all())


if __name__ == "__main__":
    main()
