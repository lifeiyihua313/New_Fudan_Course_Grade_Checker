"""Email notifications via QQ SMTP — diagnostics + 465/587 fallback.

All sender / recipient / auth defaults come from :mod:`src.config`,
matching the GitHub Actions secret names (``QQ_EMAIL_SENDER``, ``QQ_SMTP``).
"""

import smtplib
import socket
import ssl
from email.header import Header
from email.mime.text import MIMEText
from email.utils import formataddr

from src import config

_TIMEOUT = 15


def _try_send(host, port, use_ssl, sender, auth_code, recipient, message):
    """Attempt one connection mode. Returns (ok, error_message)."""
    mode = "SMTP_SSL" if use_ssl else "SMTP+STARTTLS"
    print(f"[*] Trying {mode} on {host}:{port}...")
    try:
        if use_ssl:
            server = smtplib.SMTP_SSL(
                host, port, timeout=_TIMEOUT,
                context=ssl.create_default_context(),
            )
        else:
            server = smtplib.SMTP(host, port, timeout=_TIMEOUT)
            server.ehlo()
            server.starttls(context=ssl.create_default_context())
            server.ehlo()
        with server:
            server.login(sender, auth_code)
            server.sendmail(sender, [recipient], message.as_string())
        return True, None
    except smtplib.SMTPAuthenticationError as e:
        return False, f"AUTH failed: {e}"
    except smtplib.SMTPException as e:
        return False, f"{type(e).__name__}: {e}"
    except socket.timeout:
        return False, "socket timeout"
    except OSError as e:
        return False, f"OSError: {e}"


def send_email(
    subject: str,
    body: str,
    recipient_email: str = None,
    sender_email: str = None,
    smtp_auth_code: str = None,
) -> bool:
    """Send a plain-text email.  Returns True on success.

    Missing config is a soft-fail (prints + returns False) rather than a
    raise, so a misconfigured SMTP secret never aborts the whole crawl.
    """
    sender_email = sender_email or config.SMTP_EMAIL
    smtp_auth_code = smtp_auth_code or config.SMTP_PASSWORD
    recipient_email = recipient_email or config.RECEIVER_EMAIL

    if not sender_email or not smtp_auth_code:
        print("[-] Email skipped: QQ_EMAIL_SENDER / QQ_SMTP not configured.")
        return False
    if not recipient_email:
        print("[-] Email skipped: no recipient (need StuId or RECEIVER_EMAIL).")
        return False

    smtp_auth_code = smtp_auth_code.strip()
    code_ok = "OK" if len(smtp_auth_code) == 16 else "SUSPICIOUS (should be 16)"
    print(f"[*] Email config: from={sender_email}, to={recipient_email}, "
          f"auth_code_len={len(smtp_auth_code)} [{code_ok}]")

    message = MIMEText(body, "plain", "utf-8")
    message["From"] = formataddr(("Fudan Grade Monitor", sender_email))
    message["To"] = recipient_email
    message["Subject"] = Header(subject, "utf-8")

    host = config.SMTP_HOST
    # 465 SSL first (matches config); 587 STARTTLS as fallback for
    # cloud/datacenter egress IPs (like GitHub Actions) that QQ may
    # reject on 465 during the SSL handshake.
    attempts = [(465, True), (587, False)]
    last_err = None
    for port, use_ssl in attempts:
        ok, err = _try_send(
            host, port, use_ssl, sender_email, smtp_auth_code,
            recipient_email, message,
        )
        if ok:
            print(f"[+] Email sent via {host}:{port} to {recipient_email}")
            return True
        print(f"[-] Attempt on {host}:{port} failed: {err}")
        last_err = err

    print(f"[-] All SMTP attempts failed. Last error: {last_err}")
    print("[-] Likely causes, in order of probability:")
    print("    1. QQ_SMTP secret is not the 16-char authorization code")
    print("    2. SMTP service not enabled in QQ Mail settings")
    print("    3. QQ Mail blocking GitHub Actions egress IPs")
    return False
