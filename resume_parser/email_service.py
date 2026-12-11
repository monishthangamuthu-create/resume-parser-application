from __future__ import annotations
import os
import smtplib
import ssl
from email.message import EmailMessage
from urllib.parse import urlencode

class EmailConfigurationError(RuntimeError):
    pass

def configured() -> bool:
    return bool(os.getenv("SMTP_HOST") and os.getenv("SMTP_FROM") and os.getenv("APP_BASE_URL"))

def send_account_link(address: str, token: str, kind: str) -> None:
    if not configured():
        raise EmailConfigurationError("Email delivery is not configured. Set SMTP_HOST, SMTP_FROM, and APP_BASE_URL.")
    base = os.environ["APP_BASE_URL"].rstrip("/")
    url = base + "/?" + urlencode({kind: token})
    subject, action = ("Verify your Resume Parser account", "verify your email") if kind == "verify" else ("Reset your Resume Parser password", "reset your password")
    message = EmailMessage()
    message["Subject"] = subject
    message["From"] = os.environ["SMTP_FROM"]
    message["To"] = address
    message.set_content(f"Use this secure link to {action}:\n\n{url}\n\nThis link expires in one hour. If you did not request this, you can ignore this email.")
    host = os.environ["SMTP_HOST"]
    port = int(os.getenv("SMTP_PORT", "587"))
    user, password = os.getenv("SMTP_USER"), os.getenv("SMTP_PASSWORD")
    if os.getenv("SMTP_USE_SSL", "0") == "1":
        with smtplib.SMTP_SSL(host, port, context=ssl.create_default_context(), timeout=20) as smtp:
            if user: smtp.login(user, password or "")
            smtp.send_message(message)
    else:
        with smtplib.SMTP(host, port, timeout=20) as smtp:
            smtp.starttls(context=ssl.create_default_context())
            if user: smtp.login(user, password or "")
            smtp.send_message(message)
