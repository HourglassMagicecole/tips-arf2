"""SQLAlchemy 2.0 DeclarativeBase 및 공통 믹스인.

모든 ORM 모델이 상속하는 Base 클래스와
id(UUID PK), created_at, updated_at을 제공하는 TimestampMixin을 정의한다.
"""

from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import DateTime, Uuid, func
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    """SQLAlchemy 2.0 DeclarativeBase.

    모든 ORM 모델은 이 클래스를 상속한다.
    declarative_base() 함수 대신 클래스 상속 방식을 사용한다.
    """


class TimestampMixin:
    """공통 컬럼 믹스인: id(UUID PK), created_at, updated_at.

    모든 ORM 모델에 UUID 기본 키와 생성/수정 타임스탬프를 제공한다.
    server_default=func.now()로 DB 서버 시각 기준 일관성을 보장한다.
    """

    id: Mapped[UUID] = mapped_column(
        Uuid,
        primary_key=True,
        default=uuid4,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
    )
