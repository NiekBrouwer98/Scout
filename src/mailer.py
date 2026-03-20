"""Send the HTML digest via SMTP."""

import logging
import smtplib
from datetime import datetime
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText

logger = logging.getLogger(__name__)


def send_digest(html: str, config: dict, paper_count: int) -> None:
    email_cfg = config["email"]
    smtp_host = email_cfg["smtp_host"]
    smtp_port = email_cfg["smtp_port"]
    use_tls = email_cfg.get("use_tls", True)
    sender = email_cfg["sender_email"]
    password = email_cfg["sender_password"]
    recipients = email_cfg["recipients"]
    subject_prefix = email_cfg.get("subject_prefix", "Weekly AI Paper Digest")

    today = datetime.now().strftime("%d %b %Y")
    subject = f"{subject_prefix} — {today} ({paper_count} papers)"

    msg = MIMEMultipart("alternative")
    msg["Subject"] = subject
    msg["From"] = sender
    msg["To"] = ", ".join(recipients)

    # Plain-text fallback
    plain = (
        f"{subject}\n\n"
        f"This digest contains {paper_count} new papers.\n"
        "Please view this email in an HTML-capable email client."
    )
    msg.attach(MIMEText(plain, "plain", "utf-8"))
    msg.attach(MIMEText(html, "html", "utf-8"))

    logger.info(f"Sending digest to {recipients} via {smtp_host}:{smtp_port}")

    try:
        if use_tls:
            with smtplib.SMTP(smtp_host, smtp_port, timeout=30) as server:
                server.ehlo()
                server.starttls()
                server.ehlo()
                server.login(sender, password)
                server.sendmail(sender, recipients, msg.as_string())
        else:
            with smtplib.SMTP_SSL(smtp_host, smtp_port, timeout=30) as server:
                server.login(sender, password)
                server.sendmail(sender, recipients, msg.as_string())

        logger.info("Digest sent successfully")
    except smtplib.SMTPAuthenticationError:
        logger.error(
            "SMTP authentication failed. "
            "For Gmail, use an App Password (not your regular password): "
            "https://support.google.com/accounts/answer/185833"
        )
        raise
    except Exception as e:
        logger.error(f"Failed to send digest: {e}")
        raise
