from pydantic import BaseModel, Field


class QuickAction(BaseModel):
    key: str
    title: str
    subtitle: str
    target: str


class AdaptiveCard(BaseModel):
    key: str
    title: str
    body: str
    cta_label: str
    cta_target: str
    urgency: str


class DashboardResponse(BaseModel):
    greeting: str
    daily_tip: str
    quick_actions: list[QuickAction]
    upcoming_appointment: str
    medication_preview: str
    show_admin_shortcut: bool
    disclaimer: str
    profile_summary: str | None = None
    care_plan_score: int | None = None
    adaptive_cards: list[AdaptiveCard] = Field(default_factory=list)
