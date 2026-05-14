from datetime import datetime
from enum import Enum
from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator, model_validator

# Canonical duration keys sent to triage after normalization
DurationBucket = Literal["today", "1_2_days", "3_plus_days", "1_week_plus"]

# Red-flag question ids (client sends dict[id, bool]; missing keys treated as False)
RED_FLAG_KEYS = frozenset(
    {
        "severe_breathlessness",
        "confusion_new",
        "fainting_or_near_faint",
        "stiff_neck_with_fever",
        "cant_keep_fluids_down",
        "severe_bleeding",
        "pregnancy_severe_pain_or_bleeding",
        "sudden_severe_worst_headache",
        "crushing_chest_pain",
        "facial_drooping_weakness_numbness",
    }
)


class UrgencyLevel(str, Enum):
    emergency = "emergency"
    same_day_clinic = "same_day_clinic"
    routine_clinic = "routine_clinic"
    self_care = "self_care"
    pharmacy = "pharmacy"


class AgeBand(str, Enum):
    under_5 = "under_5"
    age_5_64 = "age_5_64"
    age_65_plus = "age_65_plus"


class RiskContext(BaseModel):
    age_band: AgeBand = AgeBand.age_5_64
    pregnant: bool | None = None
    higher_risk_conditions: bool = False


class AppActions(BaseModel):
    book_appointment: bool = False
    find_clinic: bool = False
    chat: bool = False
    reminder: bool = False


def normalize_duration(raw: str) -> str:
    """Map client duration strings to canonical buckets."""
    s0 = raw.strip().lower()
    if "week" in s0 or "week+" in s0.replace(" ", ""):
        return "1_week_plus"
    if "3+" in s0 or "3 +" in s0:
        return "3_plus_days"
    s = s0.replace(" ", "_").replace("-", "_")
    if s in ("today",):
        return "today"
    if s in ("1_2_days", "1_2", "1to2", "1_to_2_days"):
        return "1_2_days"
    if s in ("3_plus_days", "3+", "3plus", "3_5_days", "3_5"):
        return "3_plus_days"
    if s in ("1_week_plus", "1week+", "more_than_5_days", "more_than_5", "1_week", "week_plus"):
        return "1_week_plus"
    # legacy mobile/API
    if "more_than" in s or "5_days" in s or "5+" in s:
        return "1_week_plus"
    if "3" in s and ("5" in s or "day" in s):
        return "3_plus_days"
    if "1" in s and "2" in s:
        return "1_2_days"
    return "today"


def normalize_stored_urgency(value: str) -> str:
    """Map legacy Firestore result_level to new urgency strings for API responses."""
    key = str(value).strip().upper()
    legacy = {
        "EMERGENCY": UrgencyLevel.emergency.value,
        "URGENT": UrgencyLevel.same_day_clinic.value,
        "CONSULT": UrgencyLevel.routine_clinic.value,
        "SELF_CARE": UrgencyLevel.self_care.value,
    }
    if key in legacy:
        return legacy[key]
    low = str(value).strip().lower()
    if low in {e.value for e in UrgencyLevel}:
        return low
    return UrgencyLevel.routine_clinic.value


class SymptomCheckRequest(BaseModel):
    symptoms: list[str] = Field(min_length=1)
    duration: str
    severity: str
    red_flags: dict[str, bool] = Field(default_factory=dict)
    risk_context: RiskContext = Field(default_factory=RiskContext)

    @model_validator(mode="after")
    def normalize_duration_field(self) -> "SymptomCheckRequest":
        object.__setattr__(self, "duration", normalize_duration(self.duration))
        sev = self.severity.strip().lower()
        object.__setattr__(self, "severity", sev)
        return self

    @field_validator("red_flags", mode="before")
    @classmethod
    def coerce_red_flags(cls, v: Any) -> dict[str, bool]:
        if not isinstance(v, dict):
            return {}
        out: dict[str, bool] = {}
        for k, val in v.items():
            ks = str(k).strip()
            if ks in RED_FLAG_KEYS:
                out[ks] = bool(val)
        return out


class SymptomCheckResponse(BaseModel):
    id: str
    urgency_level: UrgencyLevel
    possible_causes_disclaimer: str
    reason_for_recommendation: str
    next_steps: list[str]
    app_actions: AppActions
    created_at: datetime
    # Backward-compatible one-liners for older clients / logs
    possible_explanation: str = ""
    recommended_next_steps: str = ""

    @model_validator(mode="after")
    def fill_legacy_strings(self) -> "SymptomCheckResponse":
        if not self.possible_explanation:
            object.__setattr__(self, "possible_explanation", self.possible_causes_disclaimer)
        if not self.recommended_next_steps:
            object.__setattr__(self, "recommended_next_steps", "\n".join(self.next_steps))
        return self


class SymptomCheckHistoryItem(BaseModel):
    id: str
    symptoms: list[str]
    duration: str
    severity: str
    result_level: str
    possible_explanation: str = ""
    recommended_next_steps: str = ""
    possible_causes_disclaimer: str = ""
    reason_for_recommendation: str = ""
    next_steps: list[str] = Field(default_factory=list)
    app_actions: AppActions | None = None
    created_at: datetime

    @field_validator("result_level", mode="before")
    @classmethod
    def coerce_result_level(cls, v: Any) -> str:
        return normalize_stored_urgency(str(v))

    @model_validator(mode="after")
    def fill_missing_history_fields(self) -> "SymptomCheckHistoryItem":
        if not self.possible_causes_disclaimer and self.possible_explanation:
            object.__setattr__(self, "possible_causes_disclaimer", self.possible_explanation)
        if not self.possible_explanation and self.possible_causes_disclaimer:
            object.__setattr__(self, "possible_explanation", self.possible_causes_disclaimer)
        if not self.next_steps and self.recommended_next_steps:
            parts = [p.strip() for p in self.recommended_next_steps.split("\n") if p.strip()]
            object.__setattr__(self, "next_steps", parts if parts else [self.recommended_next_steps])
        if self.app_actions is None:
            object.__setattr__(self, "app_actions", AppActions())
        return self
