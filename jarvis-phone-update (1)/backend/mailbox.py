"""Read-only email access over IMAP (Gmail app password, Outlook, etc.). Nothing is sent, deleted or marked as read."""
import email, imaplib, re
from email.header import decode_header, make_header
import core, tools


def _dec(v):
    try:
        return str(make_header(decode_header(v or "")))
    except Exception:
        return v or ""


def _conn():
    c = core.get_settings()["phone"]
    pw = core.get_key("email_pw")
    if not (c["email_user"] and pw):
        raise RuntimeError("Email isn't set up yet. Open the Phone page and add your email address and app password.")
    M = imaplib.IMAP4_SSL(c["email_host"], timeout=30)
    M.login(c["email_user"], pw)
    M.select("INBOX", readonly=True)
    return M


def latest_uid():
    M = _conn()
    try:
        _, data = M.uid("search", None, "ALL")
        ids = [int(x) for x in data[0].split()]
        return max(ids) if ids else 0
    finally:
        try: M.logout()
        except Exception: pass


def fetch_headers(unread_only=True, limit=8, since_uid=None):
    M = _conn()
    try:
        _, data = M.uid("search", None, "UNSEEN" if unread_only else "ALL")
        uids = [int(x) for x in data[0].split()]
        if since_uid is not None:
            uids = [u for u in uids if u > since_uid]
        rows = []
        for u in uids[-limit:][::-1]:
            _, d = M.uid("fetch", str(u), "(BODY.PEEK[HEADER.FIELDS (FROM SUBJECT DATE)])")
            msg = email.message_from_bytes(d[0][1])
            rows.append({"uid": u, "from": _dec(msg["From"]), "subject": _dec(msg["Subject"]), "date": msg["Date"] or ""})
        return rows
    finally:
        try: M.logout()
        except Exception: pass


@tools.tool("check_email", "email", "check_email(unread_only=true, limit=8) - list recent emails: id, sender, subject, date")
def check_email(ctx, unread_only=True, limit=8):
    only = str(unread_only).lower() not in ("false", "0", "no")
    rows = fetch_headers(only, min(int(limit), 20))
    if not rows:
        return "No unread emails." if only else "No emails found."
    return "\n".join(f"[{r['uid']}] {r['from']} | {r['subject']} | {r['date']}" for r in rows)


@tools.tool("read_email", "email", "read_email(id) - read the body of one email by its id from check_email")
def read_email(ctx, id):
    M = _conn()
    try:
        _, d = M.uid("fetch", str(int(id)), "(BODY.PEEK[])")
        msg = email.message_from_bytes(d[0][1])
        body = ""
        for part in msg.walk():
            if part.get_content_type() == "text/plain" and not part.get_filename():
                body = (part.get_payload(decode=True) or b"").decode(part.get_content_charset() or "utf-8", "replace")
                break
        if not body:
            for part in msg.walk():
                if part.get_content_type() == "text/html":
                    html = (part.get_payload(decode=True) or b"").decode(part.get_content_charset() or "utf-8", "replace")
                    body = re.sub(r"<[^>]+>", " ", html)
                    break
        body = re.sub(r"\s+", " ", body).strip()[:3500]
        return f"From: {_dec(msg['From'])}\nSubject: {_dec(msg['Subject'])}\nDate: {msg['Date']}\n\n{body}"
    finally:
        try: M.logout()
        except Exception: pass
