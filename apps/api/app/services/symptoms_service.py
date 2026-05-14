"""Deprecated: triage logic lives in ``app.services.symptom_triage``."""

from app.services.symptom_triage import evaluate_triage

__all__ = ["evaluate_triage"]
