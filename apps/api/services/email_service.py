from __future__ import annotations

import logging

import resend

from apps.api.config import get_settings

logger = logging.getLogger(__name__)


class EmailService:
    def __init__(self) -> None:
        settings = get_settings()
        resend.api_key = settings.RESEND_API_KEY
        self._from = settings.RESEND_FROM_EMAIL
        self._frontend_url = settings.FRONTEND_URL

    async def send_password_reset(self, to_email: str, reset_token: str) -> None:
        reset_url = f"{self._frontend_url}/reset-password?token={reset_token}"
        try:
            resend.Emails.send({
                "from": self._from,
                "to": to_email,
                "subject": "Reset your CareerAgent password",
                "html": f"""
                <div style="font-family:sans-serif;max-width:480px;margin:0 auto">
                  <h2>Reset your password</h2>
                  <p>Click the link below to set a new password. This link expires in 1 hour.</p>
                  <a href="{reset_url}" style="display:inline-block;padding:12px 24px;background:#06b6d4;color:#fff;border-radius:6px;text-decoration:none;font-weight:600">
                    Reset Password
                  </a>
                  <p style="margin-top:24px;color:#6b7280;font-size:12px">
                    If you didn't request this, ignore this email.
                  </p>
                </div>
                """,
            })
            logger.info(f"Password reset email sent to {to_email}")
        except Exception as e:
            logger.error(f"Failed to send reset email to {to_email}: {e}")
            raise

    async def send_welcome(self, to_email: str, full_name: str) -> None:
        try:
            resend.Emails.send({
                "from": self._from,
                "to": to_email,
                "subject": "Welcome to CareerAgent",
                "html": f"""
                <div style="font-family:sans-serif;max-width:480px;margin:0 auto">
                  <h2>Welcome, {full_name}!</h2>
                  <p>Your CareerAgent account is ready. Start by building your candidate profile.</p>
                </div>
                """,
            })
        except Exception as e:
            logger.warning(f"Welcome email failed for {to_email}: {e}")
