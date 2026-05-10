from app.services.firestore_repositories import daily_tip, list_tips


def get_daily_tip():
    return daily_tip()


def list_health_tips(category: str | None = None) -> list[dict]:
    return list_tips(category)
