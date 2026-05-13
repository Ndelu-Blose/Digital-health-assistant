from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Protocol

import httpx

from app.core.config import settings

logger = logging.getLogger(__name__)

RESEND_ENDPOINT = "https://api.resend.com/emails"


@dataclass
class EmailSendResult:
    ok: bool
    provider: str
    message_id: str | None = None
    error: str | None = None


class EmailProvider(Protocol):
    name: str

    def send(
        self,
        *,
        to: str,
        subject: str,
        html: str,
        text: str,
        reply_to: str | None,
    ) -> EmailSendResult: ...


class ConsoleEmailProvider:
    name = "console"

    def send(
        self,
        *,
        to: str,
        subject: str,
        html: str,
        text: str,
        reply_to: str | None,
    ) -> EmailSendResult:
        logger.info(
            "[email:console] to=%s subject=%s reply_to=%s",
            to,
            subject,
            reply_to or "",
        )
        logger.debug("[email:console] body to=%s text=%r", to, text)
        return EmailSendResult(ok=True, provider=self.name, message_id=None)


class ResendEmailProvider:
    name = "resend"

    def __init__(self, *, api_key: str, from_address: str, from_name: str) -> None:
        self._api_key = api_key
        self._from = f"{from_name} <{from_address}>" if from_name else from_address

    def send(
        self,
        *,
        to: str,
        subject: str,
        html: str,
        text: str,
        reply_to: str | None,
    ) -> EmailSendResult:
        payload: dict[str, object] = {
            "from": self._from,
            "to": [to],
            "subject": subject,
            "html": html,
            "text": text,
        }
        if reply_to:
            payload["reply_to"] = reply_to
        headers = {
            "Authorization": f"Bearer {self._api_key}",
            "Content-Type": "application/json",
        }
        try:
            with httpx.Client(timeout=10.0) as client:
                response = client.post(RESEND_ENDPOINT, headers=headers, json=payload)
                response.raise_for_status()
                data = response.json()
        except httpx.HTTPError as exc:
            logger.warning("[email:resend] send failed to=%s subject=%s err=%s", to, subject, exc)
            return EmailSendResult(ok=False, provider=self.name, error=str(exc))
        message_id = str(data.get("id")) if isinstance(data, dict) and data.get("id") else None
        logger.info("[email:resend] sent to=%s subject=%s id=%s", to, subject, message_id or "")
        return EmailSendResult(ok=True, provider=self.name, message_id=message_id)


def _select_provider() -> EmailProvider:
    api_key = settings.resend_api_key.strip()
    if api_key:
        return ResendEmailProvider(
            api_key=api_key,
            from_address=settings.email_from_address.strip() or "noreply@dha.local",
            from_name=settings.email_from_name.strip() or "Digital Health Assistant",
        )
    return ConsoleEmailProvider()


_provider: EmailProvider | None = None


def get_email_provider() -> EmailProvider:
    global _provider
    if _provider is None:
        _provider = _select_provider()
    return _provider


def reset_email_provider() -> None:
    """Test hook: clear the cached provider so settings changes take effect."""
    global _provider
    _provider = None


def send_email(
    *,
    to: str,
    subject: str,
    html: str,
    text: str,
    reply_to: str | None = None,
) -> EmailSendResult:
    provider = get_email_provider()
    return provider.send(to=to, subject=subject, html=html, text=text, reply_to=reply_to)
