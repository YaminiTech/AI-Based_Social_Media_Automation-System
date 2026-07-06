from datetime import datetime, timezone
from sqlalchemy import DateTime, String, Integer, JSON
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base


class ResearchResult(Base):
    __tablename__ = "research_results"

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    query: Mapped[str] = mapped_column(String(500), nullable=False)
    report: Mapped[dict] = mapped_column(JSON, nullable=False)
    confidence_score: Mapped[int] = mapped_column(Integer, nullable=False)
    
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
    )
