from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.models.health_tip import HealthTip


def get_daily_tip(db: Session) -> HealthTip | None:
    featured_stmt = select(HealthTip).where(HealthTip.featured.is_(True)).order_by(desc(HealthTip.created_at)).limit(1)
    featured_tip = db.execute(featured_stmt).scalar_one_or_none()
    if featured_tip:
        return featured_tip

    fallback_stmt = select(HealthTip).order_by(desc(HealthTip.created_at)).limit(1)
    return db.execute(fallback_stmt).scalar_one_or_none()


def list_health_tips(db: Session, category: str | None = None) -> list[HealthTip]:
    stmt = select(HealthTip).order_by(desc(HealthTip.created_at))
    if category:
        stmt = stmt.where(HealthTip.category == category)
    return list(db.execute(stmt).scalars().all())
