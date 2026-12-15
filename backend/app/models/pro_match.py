"""ProMatchSnapshot ORM model for Challenger/Grandmaster match ETL data."""

from datetime import datetime, timezone

from sqlalchemy import Boolean, DateTime, Index, Integer, JSON, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


class ProMatchSnapshot(Base):
    """Stores Challenger/GM match item builds and enemy composition profiles.

    Populated in Phase 2 by the Riot API ETL pipeline and queried by the
    recommendation endpoint to prioritize proven high-elo builds when enough
    similar match snapshots exist.
    """

    __tablename__ = "pro_match_snapshots"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    match_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    patch: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    champion_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    role: Mapped[str] = mapped_column(String(16), nullable=False, index=True)
    enemy_profile_json: Mapped[dict] = mapped_column(JSON, nullable=False, default=dict)
    items_json: Mapped[list] = mapped_column(JSON, nullable=False, default=list)
    win: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
    )

    __table_args__ = (
        UniqueConstraint("match_id", "champion_id", name="uq_pro_match_match_champion"),
        Index("ix_pro_match_champ_role_patch", "champion_id", "role", "patch"),
    )
