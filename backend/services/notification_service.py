import os
from typing import Optional

import httpx

TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN")
TELEGRAM_DEFAULT_CHAT_ID = os.getenv("TELEGRAM_CHAT_ID")
RESEND_API_KEY = os.getenv("RESEND_API_KEY")
RESEND_FROM_EMAIL = os.getenv("RESEND_FROM_EMAIL", "CivicLens <onboarding@resend.dev>")


async def send_status_notification(
    *,
    issue_id: int,
    issue_title: str,
    new_status: str,
    note: Optional[str] = None,
    recipient_email: Optional[str] = None,
    telegram_chat_id: Optional[str] = None,
) -> None:
    """Send free-tier Telegram and/or Resend email alerts when an issue status changes."""
    message = f"CivicLens Update (#{issue_id}): '{issue_title}' is now {new_status}."
    if note:
        message += f"\nNote: {note}"

    chat_id = telegram_chat_id or TELEGRAM_DEFAULT_CHAT_ID
    if TELEGRAM_BOT_TOKEN and chat_id:
        try:
            async with httpx.AsyncClient(timeout=8.0) as client:
                await client.post(
                    f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/sendMessage",
                    json={"chat_id": chat_id, "text": message},
                )
        except Exception:
            pass

    if RESEND_API_KEY and recipient_email:
        try:
            async with httpx.AsyncClient(timeout=8.0) as client:
                await client.post(
                    "https://api.resend.com/emails",
                    headers={"Authorization": f"Bearer {RESEND_API_KEY}"},
                    json={
                        "from": RESEND_FROM_EMAIL,
                        "to": [recipient_email],
                        "subject": f"CivicLens #{issue_id}: {new_status}",
                        "text": message,
                    },
                )
        except Exception:
            pass
