from datetime import datetime, timezone
from sqlalchemy import DateTime, String, Integer, Float
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base


class APILog(Base):
    __tablename__ = "api_logs"

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    endpoint: Mapped[str] = mapped_column(String(250), nullable=False)
    status: Mapped[int] = mapped_column(Integer, nullable=False)
    response_time: Mapped[float] = mapped_column(Float, nullable=False)  # in seconds
    
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
    )
