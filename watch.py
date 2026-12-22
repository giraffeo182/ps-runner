"""Emails when the server behind the hourly runs stops checking in.

Every hour it writes "checkin" here: when it did, and when its own scanner
last went round. watch.yml runs this a few times a day.

  python watch.py check   prints ok or stale (nothing else: these logs are public)
  python watch.py email   sends the alert
  python watch.py test    sends a test email
"""
import json
import os
import smtplib
import sys
from datetime import datetime, timedelta, timezone
from email.message import EmailMessage
from pathlib import Path

FILE = Path(__file__).resolve().parent / "checkin"
MAX_AGE = timedelta(hours=3)        # it checks in hourly, so this is 2-3 missed
SCANNER_MAX_AGE = timedelta(hours=1)    # against the check-in: it goes round every few minutes


def parse(t):
    try:
        return datetime.strptime(t, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
    except (TypeError, ValueError):
        return None


def problem(text, now):
    """(subject, message) if something's wrong, else None."""
    try:
        d = json.loads(text)
        server, scanner = d.get("server"), d.get("scanner")
    except (ValueError, AttributeError):
        server = scanner = None
    seen = parse(server)
    if not seen or now - seen > MAX_AGE:
        ago = f"{(now - seen).total_seconds() / 3600:.0f} hours ago" if seen else "never, as far as this check can tell"
        return ("the server looks down",
                f"The always-on server last checked in {ago}. While it's down, the ETB Scanner and "
                f"Card Hunter's hourly runs are both stopped.\n\n"
                f"In Oracle Cloud, open Compute -> Instances and start it if it's stopped; it picks up "
                f"where it left off. If it's gone, server/README.txt has the steps to set up a new one. "
                f"Until then, Run now on the dashboard still works.")
    if scanner == "off":
        return None
    last = parse(scanner)
    if not last or seen - last > SCANNER_MAX_AGE:
        return ("the ETB Scanner looks stuck",
                "The always-on server is up, but its ETB Scanner hasn't finished a pass in over an hour. "
                "Card Hunter's hourly runs aren't affected.\n\n"
                "On the server: sudo systemctl restart pokesniper-etb")
    return None


def send(subject, text):
    user = os.environ["GMAIL_ADDRESS"].strip()
    msg = EmailMessage()
    msg["Subject"], msg["From"] = f"PokeSniper: {subject}", f"PokeSniper <{user}>"
    msg["To"] = os.environ.get("REPORT_TO", "").strip() or user
    msg.set_content(text)
    with smtplib.SMTP_SSL("smtp.gmail.com", 465, timeout=60) as smtp:
        smtp.login(user, os.environ["GMAIL_APP_PASSWORD"].replace(" ", ""))
        smtp.send_message(msg)


def main():
    what = sys.argv[1] if len(sys.argv) > 1 else "check"
    if what == "test":
        return send("test of the server-down alert",
                    "This is only a test. If the always-on server stops checking in, you'll get an email "
                    "like this one, once a day until it's back.")
    found = problem(FILE.read_text(encoding="utf-8") if FILE.exists() else "", datetime.now(timezone.utc))
    if what == "email" and found:
        send(found[0], found[1] + "\n\nYou'll get this once a day until it's fixed.")
    elif what == "check":
        print("stale" if found else "ok")


if __name__ == "__main__":
    main()
