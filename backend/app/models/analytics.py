from datetime import datetime, timezone
from sqlalchemy import DateTime, String, Float
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base


class Analytics(Base):
    __tablename__ = "analytics"

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    query: Mapped[str] = mapped_column(String(500), nullable=False)
    execution_time: Mapped[float] = mapped_column(Float, nullable=False)  # in seconds
    
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
    )
