import re
import time
import ssl
import smtplib
from email.message import EmailMessage
from email.utils import formataddr, parseaddr

import streamlit as st


st.set_page_config(page_title="Job Application Email Sender", page_icon="📧", layout="centered")

st.title("📧 Job Application Email Sender")
st.caption("Send a separate email to each recruiter through Gmail SMTP.")

st.info(
    "Use this only for recruiters you have a legitimate reason to contact. "
    "A sending delay does not guarantee that Gmail will treat a campaign as non-spam."
)

EMAIL_RE = re.compile(r"^[A-Za-z0-9.!#$%&'*+/=?^_`{|}~-]+@[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?(?:\\.[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?)+$")


def clean_recipients(raw_text: str):
    """Return unique valid addresses and invalid entries."""
    valid = []
    invalid = []
    seen = set()

    for item in raw_text.split(","):
        address = item.strip()
        if not address:
            continue

        # Reject display-name forms and malformed addresses; this input expects addresses only.
        _, parsed = parseaddr(address)
        if parsed != address or not EMAIL_RE.fullmatch(address):
            invalid.append(address)
            continue

        key = address.casefold()
        if key not in seen:
            seen.add(key)
            valid.append(address)

    return valid, invalid


def build_message(sender_email, candidate_name, recipient, subject, body, attachment):
    message = EmailMessage()
    message["From"] = formataddr((candidate_name.strip(), sender_email.strip()))
    message["To"] = recipient
    message["Subject"] = subject.strip()
    message.set_content(body)

    if attachment is not None:
        filename = attachment.name
        data = attachment.getvalue()
        suffix = filename.lower().rsplit(".", 1)[-1] if "." in filename else ""
        if suffix == "pdf":
            maintype, subtype = "application", "pdf"
        else:
            maintype, subtype = (
                "application",
                "vnd.openxmlformats-officedocument.wordprocessingml.document",
            )
        message.add_attachment(
            data,
            maintype=maintype,
            subtype=subtype,
            filename=filename,
        )

    return message


with st.form("email_form"):
    sender_email = st.text_input("Sender Gmail Address", placeholder="yourname@gmail.com")
    app_password = st.text_input(
        "Gmail App Password",
        type="password",
        help="Enter the 16-character Google App Password. It is used only for this run and is not written to a file or database.",
    )
    candidate_name = st.text_input("Candidate Name", placeholder="Your full name")
    recruiter_text = st.text_area(
        "Recruiter Emails",
        placeholder="recruiter1@example.com, recruiter2@example.com",
        height=110,
    )
    subject = st.text_input("Email Subject", placeholder="Application for [Job Title]")
    body = st.text_area("Email Body", height=220, placeholder="Dear Recruiter, ...")
    attachment = st.file_uploader(
        "Resume Attachment (PDF or DOCX)",
        type=["pdf", "docx"],
        accept_multiple_files=False,
    )
    delay = st.slider("Delay between emails (seconds)", min_value=2, max_value=5, value=3)
    submitted = st.form_submit_button("Validate and send emails", type="primary")

if submitted:
    valid_recipients, invalid_recipients = clean_recipients(recruiter_text)

    errors = []
    if not sender_email.strip() or not EMAIL_RE.fullmatch(sender_email.strip()):
        errors.append("Enter a valid sender email address.")
    elif not sender_email.strip().lower().endswith("@gmail.com"):
        errors.append("The sender address must be a Gmail address.")
    if not app_password.strip():
        errors.append("Enter your Gmail App Password.")
    if app_password.strip() and len(app_password.replace(" ", "")) != 16:
        errors.append("The Gmail App Password should contain 16 characters (spaces are ignored).")
    if not candidate_name.strip():
        errors.append("Enter the candidate name.")
    if not valid_recipients:
        errors.append("Enter at least one valid recruiter email address.")
    if not subject.strip():
        errors.append("Enter an email subject.")
    if "\r" in subject or "\n" in subject:
        errors.append("The subject cannot contain line breaks.")
    if not body.strip():
        errors.append("Enter the email body.")
    if attachment is None:
        errors.append("Upload your resume as a PDF or DOCX file.")

    if errors:
        for error in errors:
            st.error(error)
    else:
        if invalid_recipients:
            st.warning("Skipped invalid email entries: " + ", ".join(invalid_recipients))

        st.write(f"Ready to send **{len(valid_recipients)}** individual email(s).")
        progress = st.progress(0)
        status = st.empty()
        results = []

        # Gmail App Passwords are commonly displayed with spaces; remove them for SMTP login.
        password = app_password.replace(" ", "")
        smtp = None
        try:
            context = ssl.create_default_context()
            smtp = smtplib.SMTP_SSL("smtp.gmail.com", 465, context=context, timeout=30)
            smtp.login(sender_email.strip(), password)

            for index, recipient in enumerate(valid_recipients):
                try:
                    msg = build_message(
                        sender_email, candidate_name, recipient, subject, body, attachment
                    )
                    # One recipient per message: no CC or BCC.
                    smtp.send_message(msg)
                    results.append((recipient, "Sent", ""))
                    status.success(f"Sent {index + 1}/{len(valid_recipients)}: {recipient}")
                except smtplib.SMTPAuthenticationError:
                    raise
                except Exception as exc:
                    results.append((recipient, "Failed", f"{type(exc).__name__}: {exc}"))
                    status.error(f"Failed: {recipient} — {type(exc).__name__}: {exc}")

                progress.progress((index + 1) / len(valid_recipients))
                if index < len(valid_recipients) - 1:
                    time.sleep(delay)

            st.success("Sending process completed.")
        except smtplib.SMTPAuthenticationError:
            st.error(
                "Gmail authentication failed. Check the Gmail address and App Password. "
                "Make sure 2-Step Verification is enabled and use a Google App Password, "
                "not your normal Gmail password."
            )
        except (smtplib.SMTPException, OSError) as exc:
            st.error(f"Gmail SMTP connection/sending error: {type(exc).__name__}: {exc}")
        except Exception as exc:
            st.error(f"Unexpected error: {type(exc).__name__}: {exc}")
        finally:
            if smtp is not None:
                try:
                    smtp.quit()
                except Exception:
                    pass

        if results:
            st.subheader("Sending results")
            for recipient, outcome, detail in results:
                if outcome == "Sent":
                    st.write(f"✅ **{recipient}** — Sent")
                else:
                    st.write(f"❌ **{recipient}** — Failed: {detail}")

st.divider()
st.caption(
    "Security: this app does not store credentials or email data persistently. "
    "Do not share your App Password or deploy this app publicly."
)
