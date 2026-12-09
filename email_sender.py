"""Sends exam results to the student's registered email.

Sender settings are read from email_config.json (next to the script / .exe):

{
    "smtp_server": "smtp.gmail.com",
    "smtp_port": 465,
    "sender_email": "your.address@gmail.com",
    "app_password": "xxxx xxxx xxxx xxxx"
}

For Gmail, app_password must be a Google "App Password" (needs 2-Step Verification on),
not the normal Gmail password: https://myaccount.google.com/apppasswords
"""
import html
import json
import os
import smtplib
import ssl
from datetime import datetime
from email.message import EmailMessage

from attension_sensor import app_dir
from certificate import make_certificate_pdf, certificate_id
from quiz_bank import pass_mark, has_passed

CONFIG_FILE = os.path.join(app_dir(), "email_config.json")


def load_email_config():
    if not os.path.exists(CONFIG_FILE):
        return None
    with open(CONFIG_FILE, encoding="utf-8") as f:
        cfg = json.load(f)
    if not cfg.get("sender_email") or not cfg.get("app_password"):
        return None
    return cfg


def _fmt(secs):
    secs = int(secs)
    return f"{secs // 60} min {secs % 60} sec"


def build_result_email(sender, to_email, result):
    name = result["username"]
    msg = EmailMessage()
    msg["Subject"] = f"Your Exam Result - Attention Monitor ({result['start']:%d %b %Y})"
    msg["From"] = sender
    msg["To"] = to_email

    quiz = result.get("quiz_type")
    has_quiz = bool(quiz and quiz != "-" and result.get("total"))
    passed = has_quiz and has_passed(result["score"], result["total"])
    needed = pass_mark(result["total"]) if has_quiz else 0

    if passed:
        msg.replace_header("Subject", f"Congratulations! Your {quiz} Certificate - Attention Monitor")
        intro = (f"Congratulations, you PASSED the {quiz} quiz with "
                 f"{result['score']} / {result['total']}!\n"
                 f"Your certificate is attached to this email as a PDF.")
    elif has_quiz:
        msg.replace_header("Subject", f"Your {quiz} Quiz Result (Not passed) - Attention Monitor")
        intro = (f"You scored {result['score']} / {result['total']} in the {quiz} quiz. "
                 f"You needed at least {needed} / {result['total']} to pass, so this attempt "
                 f"is NOT PASSED.\nYou can try again - you will get new questions next time.")
    else:
        intro = "Here is the result of your monitored exam:"

    rows = [("Student", name)]
    if has_quiz:
        rows += [("Quiz", quiz), ("Score", f"{result['score']} / {result['total']}"),
                 ("Pass mark", f"{needed} / {result['total']}"),
                 ("Result", "PASSED" if passed else "NOT PASSED")]
        if passed:
            rows.append(("Certificate ID", certificate_id(result)))
    rows += [
        ("Exam started", f"{result['start']:%d %b %Y, %I:%M %p}"),
        ("Exam ended", f"{result['end']:%d %b %Y, %I:%M %p}"),
        ("Exam duration", _fmt(result["duration_secs"])),
        ("Distractions", str(result["distractions"])),
        ("Distracted time", _fmt(result["distracted_secs"])),
        ("Exam ended by", result["ended_by"]),
    ]
    answers = result.get("answers") or []

    # ---- plain text version ----
    text = f"Hello {name},\n\n{intro}\n\n"
    text += "\n".join(f"{k}: {v}" for k, v in rows)
    if answers:
        text += "\n\nYour answers:\n"
        for i, a in enumerate(answers, 1):
            mark = "Correct" if a["correct"] else f"Wrong (correct: {a['correct_answer']})"
            text += f"\n{i}. {a['question']}\n   Your answer: {a['your_answer']} - {mark}\n"
    text += "\n\nThis is an automatic message from the Attention Monitor.\n"
    msg.set_content(text)

    # ---- HTML version ----
    esc = html.escape
    html_rows = "".join(
        f"<tr><td style='padding:6px 14px;color:#555'>{esc(k)}</td>"
        f"<td style='padding:6px 14px'><b>{esc(v)}</b></td></tr>"
        for k, v in rows
    )
    answers_html = ""
    if answers:
        answer_rows = "".join(
            f"<tr style='background:{'#ecfdf3' if a['correct'] else '#fef2f2'}'>"
            f"<td style='padding:6px 10px'>{i}</td>"
            f"<td style='padding:6px 10px'>{esc(a['question'])}</td>"
            f"<td style='padding:6px 10px'>{esc(a['your_answer'])}</td>"
            f"<td style='padding:6px 10px'>{esc(a['correct_answer'])}</td>"
            f"<td style='padding:6px 10px;text-align:center'>{'&#10004;' if a['correct'] else '&#10008;'}</td></tr>"
            for i, a in enumerate(answers, 1)
        )
        answers_html = f"""
<p style="margin-top:22px"><b>Your answers</b></p>
<table style="border-collapse:collapse;border:1px solid #ddd;font-size:14px">
<tr style="background:#f3f4f6"><th style="padding:6px 10px">#</th><th style="padding:6px 10px;text-align:left">Question</th>
<th style="padding:6px 10px;text-align:left">Your answer</th><th style="padding:6px 10px;text-align:left">Correct answer</th><th></th></tr>
{answer_rows}</table>"""

    banner = ""
    if has_quiz:
        color, bg, word = ("#15803d", "#ecfdf3", "PASSED") if passed else ("#b91c1c", "#fef2f2", "NOT PASSED")
        banner = (f"<div style='background:{bg};border-left:6px solid {color};padding:14px 18px;"
                  f"margin:12px 0;font-size:20px;font-weight:bold;color:{color}'>"
                  f"{word} &nbsp;&middot;&nbsp; {result['score']} / {result['total']}</div>")

    msg.add_alternative(f"""\
<html><body style="font-family:Arial,sans-serif">
<p>Hello {esc(name)},</p>
{banner}
<p>{esc(intro).replace(chr(10), "<br>")}</p>
<table style="border-collapse:collapse;border:1px solid #ddd">{html_rows}</table>
{answers_html}
<p style="color:#888;font-size:12px">This is an automatic message from the Attention Monitor.</p>
</body></html>""", subtype="html")

    if passed:  # attach the certificate PDF
        safe = "".join(ch if ch.isalnum() else "_" for ch in name)
        msg.add_attachment(make_certificate_pdf(result), maintype="application", subtype="pdf",
                           filename=f"Certificate_{safe}_{certificate_id(result)}.pdf")
    return msg


def _send(build, to_email, success_text):
    """Builds a message with build(sender) and sends it. Returns (ok, message)."""
    cfg = load_email_config()
    if cfg is None:
        return False, f"Email not configured: fill in {CONFIG_FILE}"
    if not to_email:
        return False, "No registered email for this account"

    msg = build(cfg["sender_email"])
    try:
        context = ssl.create_default_context()
        with smtplib.SMTP_SSL(cfg.get("smtp_server", "smtp.gmail.com"),
                              int(cfg.get("smtp_port", 465)),
                              context=context, timeout=20) as server:
            server.login(cfg["sender_email"], cfg["app_password"])
            server.send_message(msg)
        return True, success_text
    except (smtplib.SMTPAuthenticationError, smtplib.SMTPServerDisconnected):
        # Gmail rejects a bad App Password with 535 and often drops the connection
        return False, ("Could not send email: Gmail rejected the sender email / App Password "
                       f"in {CONFIG_FILE}. Create a new App Password and try again.")
    except Exception as e:
        return False, f"Could not send email: {e}"


def send_result_email(to_email, result):
    """Returns (ok, message)."""
    return _send(lambda sender: build_result_email(sender, to_email, result),
                 to_email, f"Result sent to {to_email}")


# ---------------- PASSWORD RESET EMAILS ----------------
def _simple_email(sender, to_email, subject, intro, rows, outro, highlight=None):
    """Small branded email with a table of details and an optional big highlighted value."""
    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = sender
    msg["To"] = to_email

    text = intro + "\n\n"
    if highlight:
        text += f"{highlight[0]}: {highlight[1]}\n\n"
    text += "\n".join(f"{k}: {v}" for k, v in rows) + "\n\n" + outro
    text += "\n\nThis is an automatic message from the Attention Monitor.\n"
    msg.set_content(text)

    esc = html.escape
    big = ""
    if highlight:
        big = (f"<p style='color:#555;margin:18px 0 4px'>{esc(highlight[0])}</p>"
               f"<div style='font-size:32px;font-weight:bold;letter-spacing:8px;color:#2563eb;"
               f"background:#eff4ff;padding:14px 22px;display:inline-block;border-radius:6px'>"
               f"{esc(highlight[1])}</div>")
    table = "".join(
        f"<tr><td style='padding:6px 14px;color:#555'>{esc(k)}</td>"
        f"<td style='padding:6px 14px'><b>{esc(v)}</b></td></tr>" for k, v in rows)
    msg.add_alternative(f"""\
<html><body style="font-family:Arial,sans-serif;color:#111827">
<p>{esc(intro).replace(chr(10), '<br>')}</p>
{big}
<table style="border-collapse:collapse;border:1px solid #ddd;margin-top:18px">{table}</table>
<p>{esc(outro).replace(chr(10), '<br>')}</p>
<p style="color:#888;font-size:12px">This is an automatic message from the Attention Monitor.</p>
</body></html>""", subtype="html")
    return msg


def send_reset_code_email(to_email, username, code, valid_minutes):
    """Emails the password reset code together with the account's username."""
    def build(sender):
        return _simple_email(
            sender, to_email,
            subject="Your password reset code - Attention Monitor",
            intro=f"Hello {username},\n\nWe received a request to reset the password "
                  f"for your Attention Monitor account.",
            highlight=("Your reset code", code),
            rows=[("Username", username),
                  ("Code valid for", f"{valid_minutes} minutes")],
            outro="Enter this code in the app to choose a new password.\n"
                  "If you did not ask for this, you can ignore this email. "
                  "Your password will not change.")
    return _send(build, to_email, f"Reset code sent to {to_email}")


def send_password_changed_email(to_email, username):
    """Confirms a password change and reminds the user of their username."""
    def build(sender):
        return _simple_email(
            sender, to_email,
            subject="Your password was changed - Attention Monitor",
            intro=f"Hello {username},\n\nThe password for your Attention Monitor account "
                  f"has just been changed.",
            rows=[("Username", username),
                  ("Changed on", datetime.now().strftime("%d %b %Y, %I:%M %p"))],
            outro="You can now log in with your username and new password.\n"
                  "If you did not make this change, contact your administrator straight away.")
    return _send(build, to_email, f"Confirmation sent to {to_email}")
