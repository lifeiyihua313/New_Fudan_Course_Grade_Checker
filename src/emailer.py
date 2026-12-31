"""Email notifications via QQ SMTP.

A thin wrapper kept in its own module so the crawl logic doesn't carry
smtplib boilerplate.  All sender / recipient / auth defaults come from
:mod:`src.config`, matching the GitHub Actions secret names
(``QQ_EMAIL_SENDER``, ``QQ_SMTP``).
"""

import smtplib
from email.header import Header
from email.mime.text import MIMEText
from email.utils import formataddr

from src import config

# QQ Mail: 465 = implicit SSL. 587 = STARTTLS (must use SMTP() + starttls()).
# Using SMTP_SSL on 587 is the classic cause of "Connection unexpectedly
# closed" on the first handshake.
_QQ_SSL_PORT = 465
_SMTP_TIMEOUT = 15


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

    # Guard against the most common misconfig: auth code pasted with spaces /
    # newlines, or the QQ login password used instead of the 16-char code.
    smtp_auth_code = smtp_auth_code.strip()
    if len(smtp_auth_code) != 16:
        print(f"[-] Warning: QQ_SMTP length is {len(smtp_auth_code)}, "
              "QQ auth code should be exactly 16 chars "
              "(NOT your QQ login password).")

    message = MIMEText(body, "plain", "utf-8")
    # formataddr produces a proper `Display Name <addr@qq.com>` header;
    # wrapping the whole string in Header() confuses some SMTP servers.
    message["From"] = formataddr(("Fudan Grade Monitor", sender_email))
    message["To"] = recipient_email
    message["Subject"] = Header(subject, "utf-8")

    host = config.SMTP_HOST
    port = int(config.SMTP_PORT or _QQ_SSL_PORT)

    if port != _QQ_SSL_PORT:
        print(f"[-] Warning: config.SMTP_PORT={port}; QQ Mail SSL expects "
              f"{_QQ_SSL_PORT}.  If you see 'Connection unexpectedly closed' "
              "this is usually the reason.")

    try:
        with smtplib.SMTP_SSL(host, port, timeout=_SMTP_TIMEOUT) as smtp:
            smtp.login(sender_email, smtp_auth_code)
            smtp.sendmail(sender_email, [recipient_email], message.as_string())
        print(f"[+] Email sent to {recipient_email}")
        return True
    except smtplib.SMTPAuthenticationError as e:
        print(f"[-] Email auth failed ({host}:{port}): {e}.  "
              "Check that QQ_SMTP is the 16-char authorization code, "
              "not your QQ password.")
        return False
    except Exception as e:
        print(f"[-] Email send failed ({host}:{port}): "
              f"{type(e).__name__}: {e}")
        return False
