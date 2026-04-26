from pydantic import BaseModel


class QuickAction(BaseModel):
    key: str
    title: str
    subtitle: str
    target: str


class DashboardResponse(BaseModel):
    greeting: str
    daily_tip: str
    quick_actions: list[QuickAction]
    upcoming_appointment: str
    medication_preview: str
    show_admin_shortcut: bool
    disclaimer: str
