"""Email formatting and SMTP sending with connection pooling."""

from __future__ import annotations

import html
import mimetypes
import os
import re
import smtplib
import ssl
import threading
import time
from email.message import EmailMessage
from email.utils import make_msgid

SMTP_PRESETS = {
    "Gmail (smtp.gmail.com:587)": ("smtp.gmail.com", 587),
    "Outlook / Office 365 (smtp.office365.com:587)": ("smtp.office365.com", 587),
    "Yahoo Mail (smtp.mail.yahoo.com:587)": ("smtp.mail.yahoo.com", 587),
    "iCloud Mail (smtp.mail.me.com:587)": ("smtp.mail.me.com", 587),
    "Zoho Mail (smtp.zoho.com:587)": ("smtp.zoho.com", 587),
    "Custom SMTP Server": ("", 587),
}


_WORKING_SMTP_STRATEGY: dict[str, tuple[int, str, bool]] = {}


# ================= Clean Plain-Text & Rich HTML Email Formatter =================


def clean_email_body_no_asterisks(raw_body: str) -> str:
    """Remove any raw Markdown `**` or `*` markers from the email body."""
    text = raw_body.replace("**", "")
    text = re.sub(r"^\s*\*\s+", "- ", text, flags=re.MULTILINE)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def convert_plain_email_to_rich_html(plain_body: str) -> str:
    """
    Convert the clean plain-text email into a natural HTML email where
    bullet lead-ins (`- Category Label: Detail...`) render with `<b>Category Label:</b>`.
    """
    cleaned = clean_email_body_no_asterisks(plain_body)
    lines = cleaned.splitlines()

    html_parts = [
        '<div style="font-family: Arial, Calibri, sans-serif; font-size: 14px; '
        'line-height: 1.5; color: #222222;">'
    ]
    in_list = False
    para_buffer = []

    def _flush_paragraph():
        nonlocal para_buffer
        if para_buffer:
            joined = "<br>\n".join(html.escape(l) for l in para_buffer)
            html_parts.append(f'<p style="margin: 0 0 12px 0;">{joined}</p>')
            para_buffer = []

    def _close_list():
        nonlocal in_list
        if in_list:
            html_parts.append("</ul>")
            in_list = False

    for line in lines:
        stripped = line.strip()
        if not stripped:
            _flush_paragraph()
            _close_list()
            continue

        if stripped.startswith("- ") or stripped.startswith("• "):
            _flush_paragraph()
            if not in_list:
                html_parts.append('<ul style="margin: 0 0 12px 20px; padding: 0;">')
                in_list = True
            bullet_content = stripped[2:].strip()
            if ":" in bullet_content:
                head, rest = bullet_content.split(":", 1)
                li_html = f"<b>{html.escape(head.strip())}:</b>{html.escape(rest)}"
            else:
                li_html = html.escape(bullet_content)
            html_parts.append(f'<li style="margin-bottom: 6px;">{li_html}</li>')
        else:
            _close_list()
            para_buffer.append(stripped)

    _flush_paragraph()
    _close_list()
    html_parts.append("</div>")
    return "\n".join(html_parts)


# ================= Fast Cached SMTP Sender (Proven Port 465 SSL & Port 587 STARTTLS) =================

SMTP_TIMEOUT_SECONDS = 30


def _response_text(response) -> str:
    if isinstance(response, bytes):
        return response.decode("utf-8", errors="replace").strip()
    return str(response or "").strip()


def _clean_16char_app_password(raw_pw: str, is_gmail: bool = True) -> str:
    """
    Use the exact whitespace removal (`"".join(pw.split())`) proven in GMAIL-TEST-PASSWORD-WINDOW-V2.
    Also strips surrounding quotes if pasted, and if a 32-char concatenation exists from an older
    config save, extracts the last 16 characters.
    """
    if not raw_pw:
        return ""
    s = (
        str(raw_pw)
        .replace("\xa0", " ")
        .replace("\u200b", "")
        .replace("\ufeff", "")
        .strip()
        .strip("\"'")
    )
    # If there is a 4x4 spaced Google App Password inside a longer string, take the last 4x4 match
    spaced_blocks = re.findall(
        r"([a-zA-Z]{4})\s+([a-zA-Z]{4})\s+([a-zA-Z]{4})\s+([a-zA-Z]{4})", s
    )
    if spaced_blocks and len("".join(s.split())) > 16:
        return "".join(spaced_blocks[-1])

    password = "".join(s.split())
    if is_gmail and len(password) == 32:
        return password[-16:]
    return password


def _connect_and_authenticate_single_port(
    smtp_host: str,
    port: int,
    sender_email: str,
    password: str,
    use_verified_ssl: bool = True,
    log_fn=None,
):
    """
    Exact connection & authentication sequence proven in GMAIL-TEST-PASSWORD-WINDOW-V2:
    - Port 465: `smtplib.SMTP_SSL(smtp_host, 465, timeout=30, context=context)` -> `smtp.ehlo()` -> `smtp.login()`
      (NEVER calls `starttls()` on Port 465).
    - Port 587: `smtplib.SMTP(smtp_host, 587, timeout=30)` -> `smtp.ehlo()` -> `smtp.starttls(context=context)`
      -> `smtp.ehlo()` -> `smtp.login()`.
    """
    smtp = None
    stage = "opening connection"
    connection_type = "SSL" if port == 465 else "STARTTLS"
    try:
        context = (
            ssl.create_default_context()
            if use_verified_ssl
            else ssl._create_unverified_context()
        )
        if port == 465:
            stage = "opening TLS connection (Port 465 SSL)"
            smtp = smtplib.SMTP_SSL(
                smtp_host,
                port,
                timeout=SMTP_TIMEOUT_SECONDS,
                context=context,
            )
        else:
            stage = "opening SMTP connection (Port 587 STARTTLS)"
            smtp = smtplib.SMTP(
                smtp_host,
                port,
                timeout=SMTP_TIMEOUT_SECONDS,
            )
            stage = "EHLO before STARTTLS"
            code, message = smtp.ehlo()
            if code != 250:
                raise smtplib.SMTPHeloError(code, message)

            stage = "STARTTLS"
            smtp.starttls(context=context)

        stage = "EHLO over TLS"
        code, message = smtp.ehlo()
        if code != 250:
            raise smtplib.SMTPHeloError(code, message)

        stage = "authentication"
        smtp.login(sender_email, password)
        if log_fn:
            log_fn(
                f"  • Connected & authenticated to {smtp_host}:{port} ({connection_type})"
            )
        return smtp

    except Exception:
        if smtp is not None:
            try:
                smtp.quit()
            except Exception:
                try:
                    smtp.close()
                except Exception:
                    pass
        raise


def _open_authenticated_smtp_connection(
    smtp_server: str,
    preferred_port: int,
    sender_email: str,
    sender_password: str,
    log_fn=None,
    fallback_passwords: list[str] | None = None,
    on_password_healed=None,
    allow_insecure_tls: bool = False,
):
    """
    Connect and authenticate to SMTP using the exact proven Port 465 (SSL) and Port 587 (STARTTLS)
    handshake from GMAIL-TEST-PASSWORD-WINDOW-V2.

    Certificate verification is always attempted first. Retrying WITHOUT verification (needed only
    behind antivirus / corporate TLS inspection) happens only when `allow_insecure_tls` is True,
    because sending a password over an unverified connection exposes it to interception.
    """
    clean_email = "".join(str(sender_email or "").split()).strip("\"'")
    if not clean_email:
        raise ValueError(
            "Sender email address is empty. Please enter your sender email under AI & Settings → Sender accounts."
        )

    is_gmail = clean_email.lower().endswith(("@gmail.com", "@googlemail.com"))
    smtp_host = (
        "smtp.gmail.com"
        if is_gmail
        else ((smtp_server or "smtp.gmail.com").strip() or "smtp.gmail.com")
    )

    clean_password = _clean_16char_app_password(sender_password, is_gmail=is_gmail)
    if not clean_password:
        raise ValueError(
            f"App Password for {clean_email} is empty (0 characters after removing whitespace). "
            f"Use 'Set & test' for {clean_email} under AI & Settings → Sender accounts to paste your App Password."
        )

    if is_gmail and len(clean_password) != 16:
        raise ValueError(
            f"App Password for {clean_email} has {len(clean_password)} characters after removing whitespace "
            f"(expected exactly 16 characters). Use 'Clear' then 'Set & test' under AI & Settings → Sender accounts and paste only "
            f"the 16-character Google App Password."
        )

    # Try Port 465 (SSL) and Port 587 (STARTTLS), prioritizing cached or preferred port
    ports_to_try = [465, 587] if int(preferred_port or 587) == 465 else [587, 465]
    cached = _WORKING_SMTP_STRATEGY.get(clean_email.lower())
    if cached and cached[0] in (465, 587):
        ports_to_try = [cached[0]] + [p for p in (465, 587) if p != cached[0]]

    errors = []
    for port in ports_to_try:
        try:
            srv = _connect_and_authenticate_single_port(
                smtp_host=smtp_host,
                port=port,
                sender_email=clean_email,
                password=clean_password,
                use_verified_ssl=True,
                log_fn=log_fn,
            )
            _WORKING_SMTP_STRATEGY[clean_email.lower()] = (
                port,
                "SSL" if port == 465 else "STARTTLS",
                True,
            )
            raw_compact = "".join(str(sender_password or "").split())
            if clean_password != raw_compact and on_password_healed:
                try:
                    on_password_healed(clean_email, clean_password)
                except Exception:
                    pass
            return srv

        except smtplib.SMTPAuthenticationError as auth_err:
            server_resp = _response_text(auth_err.smtp_error)
            _WORKING_SMTP_STRATEGY.pop(clean_email.lower(), None)
            raise ValueError(
                f"{smtp_host} rejected login for {clean_email} on port {port} "
                f"(SMTP {auth_err.smtp_code}, password length: {len(clean_password)} chars).\n"
                f"Server response: {server_resp}\n\n"
                f"Open AI & Settings → Sender accounts and use 'Set & Test' for {clean_email} "
                "to paste and verify your App Password."
            ) from auth_err

        except ssl.SSLError as ssl_err:
            if not allow_insecure_tls:
                errors.append(
                    f"Port {port}: TLS certificate verification failed ({ssl_err}). If antivirus or a "
                    "corporate proxy inspects TLS traffic, enable 'Allow unverified TLS' in Settings."
                )
                continue
            if log_fn:
                log_fn(f"  ⚠️ Port {port}: retrying WITHOUT certificate verification (enabled in Settings).")
            try:
                srv = _connect_and_authenticate_single_port(
                    smtp_host=smtp_host,
                    port=port,
                    sender_email=clean_email,
                    password=clean_password,
                    use_verified_ssl=False,
                    log_fn=log_fn,
                )
                _WORKING_SMTP_STRATEGY[clean_email.lower()] = (
                    port,
                    "SSL" if port == 465 else "STARTTLS",
                    False,
                )
                return srv
            except smtplib.SMTPAuthenticationError as auth_err:
                server_resp = _response_text(auth_err.smtp_error)
                raise ValueError(
                    f"{smtp_host} rejected login for {clean_email} on port {port} "
                    f"(SMTP {auth_err.smtp_code}, password length: {len(clean_password)} chars).\n"
                    f"Server response: {server_resp}"
                ) from auth_err
            except Exception as exc2:
                errors.append(f"Port {port}: {ssl_err} / {exc2}")

        except Exception as exc:
            errors.append(f"Port {port}: {type(exc).__name__}: {exc}")

    raise ConnectionError(
        f"Could not connect to {smtp_host} on Port 587 or Port 465.\nDetails:\n  - "
        + "\n  - ".join(errors)
    )


class SmtpConnectionPool:
    """
    Keeps one authenticated SMTP connection per sender open for a whole batch, so each email
    skips the TCP + TLS handshake + login (~1-3s). Stale connections are detected and reopened.
    """

    MAX_AGE_SECONDS = 240  # Gmail drops idle sessions after a few minutes; reconnect before that
    IDLE_CHECK_SECONDS = 20  # after this much idle time, NOOP-check the connection first

    def __init__(self):
        self._conns: dict[tuple[str, str], tuple[object, float, float]] = {}
        self._lock = threading.Lock()

    def get(self, key: tuple[str, str], opener):
        now = time.perf_counter()
        with self._lock:
            entry = self._conns.get(key)
        if entry:
            srv, opened_at, last_used = entry
            alive = now - opened_at < self.MAX_AGE_SECONDS
            if alive and now - last_used > self.IDLE_CHECK_SECONDS:
                try:
                    alive = srv.noop()[0] == 250
                except Exception:
                    alive = False
            if alive:
                return srv
            self.discard(key)
        srv = opener()
        with self._lock:
            self._conns[key] = (srv, now, now)
        return srv

    def mark_used(self, key: tuple[str, str]) -> None:
        with self._lock:
            entry = self._conns.get(key)
            if entry:
                self._conns[key] = (entry[0], entry[1], time.perf_counter())

    def discard(self, key: tuple[str, str]) -> None:
        with self._lock:
            entry = self._conns.pop(key, None)
        if entry:
            _close_smtp_quietly(entry[0])

    def close_all(self) -> None:
        with self._lock:
            entries = list(self._conns.values())
            self._conns.clear()
        for srv, _, _ in entries:
            _close_smtp_quietly(srv)


def _close_smtp_quietly(server) -> None:
    try:
        server.quit()
    except Exception:
        try:
            server.close()
        except Exception:
            pass


def send_email_with_attachment(
    smtp_server: str,
    smtp_port: int,
    sender_email: str,
    sender_password: str,
    recipient_email: str,
    subject: str,
    body: str,
    attachment_path: str = "",
    in_reply_to: str = "",
    log_fn=None,
    fallback_passwords: list[str] | None = None,
    on_password_healed=None,
    allow_insecure_tls: bool = False,
    smtp_pool: "SmtpConnectionPool | None" = None,
) -> str:
    """
    Send a multipart email (clean Plain-Text + Rich HTML) via direct SMTP and return `Message-ID`.
    With `smtp_pool`, the sender's authenticated connection is reused across emails.
    """
    clean_sender = "".join(str(sender_email or "").split()).strip("\"'")
    clean_recipient = "".join(str(recipient_email or "").split()).strip("\"'")
    clean_body = clean_email_body_no_asterisks(body)
    html_body = convert_plain_email_to_rich_html(clean_body)

    msg = EmailMessage()
    msg["From"] = clean_sender
    msg["To"] = clean_recipient
    msg["Subject"] = clean_email_body_no_asterisks(subject)
    domain_part = (
        clean_sender.split("@")[-1].strip() if "@" in clean_sender else "gmail.com"
    )
    msg_id = make_msgid(domain=domain_part)
    msg["Message-ID"] = msg_id
    if in_reply_to:
        msg["In-Reply-To"] = in_reply_to
        msg["References"] = in_reply_to

    msg.set_content(clean_body)
    msg.add_alternative(html_body, subtype="html")

    if attachment_path and os.path.isfile(attachment_path):
        mime_type, _ = mimetypes.guess_type(attachment_path)
        if mime_type:
            maintype, subtype = mime_type.split("/", 1)
        else:
            maintype, subtype = "application", "octet-stream"

        with open(attachment_path, "rb") as f:
            file_data = f.read()
        msg.add_attachment(
            file_data,
            maintype=maintype,
            subtype=subtype,
            filename=os.path.basename(attachment_path),
        )

    def _open():
        return _open_authenticated_smtp_connection(
            smtp_server=smtp_server.strip() or "smtp.gmail.com",
            preferred_port=int(smtp_port or 587),
            sender_email=clean_sender,
            sender_password=sender_password,
            log_fn=log_fn,
            fallback_passwords=fallback_passwords,
            on_password_healed=on_password_healed,
            allow_insecure_tls=allow_insecure_tls,
        )

    if smtp_pool is None:
        server = _open()
        try:
            server.send_message(msg)
        finally:
            _close_smtp_quietly(server)
        return msg_id

    pool_key = ((smtp_server or "").strip().lower(), clean_sender.lower())
    server = smtp_pool.get(pool_key, _open)
    try:
        server.send_message(msg)
    except (smtplib.SMTPResponseException, smtplib.SMTPRecipientsRefused):
        # The server answered and refused the message: report it, never resend.
        smtp_pool.mark_used(pool_key)
        raise
    except (smtplib.SMTPServerDisconnected, ConnectionError, OSError) as exc:
        # The reused connection died before the message was accepted: reconnect once and resend.
        smtp_pool.discard(pool_key)
        if log_fn:
            log_fn(f"  • SMTP connection was closed by the server ({type(exc).__name__}) — reconnecting...")
        server = smtp_pool.get(pool_key, _open)
        server.send_message(msg)
    smtp_pool.mark_used(pool_key)
    return msg_id
