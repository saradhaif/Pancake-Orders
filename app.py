import csv
import smtplib
import ssl
from email.message import EmailMessage
from datetime import datetime, timezone
from io import BytesIO, StringIO
from zoneinfo import ZoneInfo

import qrcode
import streamlit as st
from supabase import Client, create_client

# ---------------------------------------------------------
# The Pancake Station — New Year's Eve ordering app
# Orders are stored in Supabase (not on the Streamlit server).
# ---------------------------------------------------------

st.set_page_config(
    page_title="The Pancake Station 🥞",
    page_icon="🥞",
    layout="wide",
    initial_sidebar_state="collapsed",
)

BAHRAIN_TZ = ZoneInfo("Asia/Bahrain")

SAUCES = [
    "Nutella", "No Sauce",
]
TOPPINGS = [
    "Strawberries", "Blueberries", "Crushed Diagestive",
    "Crushed Oreos", "Crushed Nuts",
]
STATUSES = ["Pending", "Preparing", "Ready", "Collected"]


def get_secret(name, default=""):
    """Read a setting from Streamlit Secrets, with an environment fallback."""
    try:
        value = st.secrets.get(name, default)
        if value:
            return str(value)
    except Exception:
        pass
    import os
    return os.environ.get(name, default)


@st.cache_resource
def get_supabase() -> Client:
    """Create one server-side Supabase client using the private Secret key."""
    url = get_secret("SUPABASE_URL")
    secret_key = get_secret("SUPABASE_SECRET_KEY")

    if not url or not secret_key:
        raise RuntimeError(
            "Supabase connection details are missing. Add SUPABASE_URL and "
            "SUPABASE_SECRET_KEY in Streamlit app Settings → Secrets."
        )

    return create_client(url, secret_key)


def get_orders():
    return (
        get_supabase()
        .table("orders")
        .select("*")
        .order("id", desc=True)
        .execute()
        .data
    )


def add_order(name, email, pancakes, sauces, toppings, notes):
    payload = {
        "name": name.strip(),
        "email": email.strip(),
        "pancakes": int(pancakes),
        "sauces": ", ".join(sauces) if sauces else "No sauce",
        "toppings": ", ".join(toppings) if toppings else "No toppings",
        "notes": notes.strip(),
        "status": "Pending",
    }
    result = get_supabase().table("orders").insert(payload).execute()
    if not result.data:
        raise RuntimeError("Supabase did not return the saved order.")
    return result.data[0]["id"]


def send_ready_email(order):
    """Send one ready notification and record when it was sent."""
    recipient = (order.get("email") or "").strip()
    if not recipient:
        raise RuntimeError("This order does not have an email address.")

    if order.get("ready_email_sent_at"):
        return False

    sender = get_secret("EMAIL_ADDRESS")
    app_password = get_secret("EMAIL_APP_PASSWORD")
    if not sender or not app_password:
        raise RuntimeError(
            "Email settings are missing. Add EMAIL_ADDRESS and "
            "EMAIL_APP_PASSWORD in Streamlit Secrets."
        )

    message = EmailMessage()
    message["Subject"] = "Your Pancake Station order is ready! 🥞"
    message["From"] = sender
    message["To"] = recipient
    message.set_content(
    f"Hi {order.get('name', 'there')}!\n\n"
    f"Your pancake order #{order.get('id')} is ready for collection.\n\n"
)

    context = ssl.create_default_context()
    with smtplib.SMTP_SSL("smtp.gmail.com", 465, context=context) as server:
        server.login(sender, app_password)
        server.send_message(message)

    sent_at = datetime.now(timezone.utc).isoformat()
    (
        get_supabase()
        .table("orders")
        .update({"ready_email_sent_at": sent_at})
        .eq("id", order["id"])
        .execute()
    )
    return True


def update_status(order_id, status):
    (
        get_supabase()
        .table("orders")
        .update({"status": status})
        .eq("id", order_id)
        .execute()
    )


def delete_order(order_id):
    (
        get_supabase()
        .table("orders")
        .delete()
        .eq("id", order_id)
        .execute()
    )


def format_order_time(value):
    if not value:
        return "Time unavailable"
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=ZoneInfo("UTC"))
        return parsed.astimezone(BAHRAIN_TZ).strftime("%d %b %Y, %I:%M:%S %p")
    except (ValueError, TypeError):
        return str(value)


def qr_bytes(url):
    image = qrcode.make(url)
    buffer = BytesIO()
    image.save(buffer, format="PNG")
    return buffer.getvalue()


def apply_style():
    st.markdown("""
    <style>
      @import url('https://fonts.googleapis.com/css2?family=DM+Sans:wght@400;500;600;700;800&family=Playfair+Display:wght@700;800&display=swap');

      :root {
        --cream: #fffaf4;
        --paper: #ffffff;
        --brown: #563629;
        --brown-soft: #795543;
        --caramel: #b8794f;
        --peach: #f8e8d8;
        --line: #f0dfd1;
        --muted: #927b6d;
      }

      .stApp {
        background:
          radial-gradient(circle at 8% 8%, rgba(255,225,194,.55), transparent 27rem),
          linear-gradient(145deg, #fffaf4 0%, #fff4e9 52%, #f9e9dc 100%);
        color: var(--brown);
      }
      html, body, [class*="css"] { font-family: 'DM Sans', sans-serif; }
      [data-testid="stMainBlockContainer"] {
        max-width: 880px;
        padding: 1.5rem 2rem 3rem;
      }
      h1, h2, h3, h4 { color: var(--brown) !important; }
      h2 { letter-spacing: -.035em; }

      .hero {
        position: relative;
        overflow: hidden;
        background: linear-gradient(130deg, #563629 0%, #80513b 58%, #b8794f 100%);
        padding: 2.15rem 1.5rem 2rem;
        border-radius: 28px;
        color: #fffaf4;
        text-align: center;
        box-shadow: 0 18px 42px rgba(91, 54, 39, .16);
        margin: .25rem 0 1.35rem;
      }
      .hero:before, .hero:after {
        content: ""; position: absolute; border-radius: 50%;
        background: rgba(255,255,255,.07); pointer-events: none;
      }
      .hero:before { width: 190px; height: 190px; top: -105px; left: -55px; }
      .hero:after { width: 230px; height: 230px; bottom: -165px; right: -70px; }
      .hero-kicker {
        display: inline-block; padding: .35rem .8rem; margin-bottom: .65rem;
        border: 1px solid rgba(255,255,255,.25); border-radius: 999px;
        color: #ffe7d2; font-size: .72rem; font-weight: 800;
        letter-spacing: .13em; text-transform: uppercase;
      }
      .hero h1 {
        color: #fffaf4 !important; font-family: 'Playfair Display', serif;
        font-size: clamp(2rem, 5vw, 3.25rem); line-height: 1.08;
        letter-spacing: -.04em; margin: 0;
      }
      .hero p { color: #f8e8d9; margin: .65rem 0 0; font-size: 1rem; }
      .section-intro { margin: .2rem 0 1rem; }
      .section-intro h2 { margin: 0 0 .25rem; font-size: 1.55rem; }
      .section-intro p { margin: 0; color: var(--muted); font-size: .92rem; }
      .form-section-title {
        margin: .65rem 0 .25rem; color: #684633; font-size: .92rem;
        font-weight: 800; letter-spacing: .02em;
      }
      .muted { color: var(--muted); font-size: .88rem; }
      .small-note { color: var(--muted); font-size: .82rem; text-align: center; }

      div[data-testid="stForm"] {
        background: rgba(255,255,255,.88);
        border: 1px solid var(--line);
        border-radius: 24px;
        padding: 1.35rem 1.45rem 1.15rem;
        box-shadow: 0 12px 32px rgba(91, 54, 39, .055);
      }
      [data-testid="stTextInput"] input,
      [data-testid="stTextArea"] textarea,
      [data-testid="stNumberInput"] input,
      [data-testid="stMultiSelect"] [data-baseweb="select"] {
        border-radius: 13px !important;
      }
      [data-testid="stWidgetLabel"] p {
        color: #654535; font-weight: 700; font-size: .9rem;
      }
      [data-testid="stTextInput"] input,
      [data-testid="stNumberInput"] input { min-height: 2.9rem; }
      [data-testid="stTextArea"] textarea { min-height: 6rem; }
      div.stButton > button, div[data-testid="stFormSubmitButton"] > button,
      div[data-testid="stDownloadButton"] > button {
        border-radius: 14px; min-height: 3rem; font-weight: 800;
        transition: transform .15s ease, box-shadow .15s ease;
      }
      div[data-testid="stFormSubmitButton"] > button,
      div.stButton > button[kind="primary"] {
        background: linear-gradient(110deg, #68412f, #9a6042);
        border: 0; color: white; box-shadow: 0 8px 18px rgba(104,65,47,.18);
      }
      div[data-testid="stFormSubmitButton"] > button:hover,
      div.stButton > button[kind="primary"]:hover {
        background: linear-gradient(110deg, #563629, #80513b);
        color: white; transform: translateY(-1px);
      }
      [data-testid="stMetric"] {
        background: rgba(255,255,255,.86); border: 1px solid var(--line);
        padding: 12px; border-radius: 16px;
      }
      [data-testid="stAlert"] { border-radius: 16px; }
      [data-testid="stExpander"] {
        background: rgba(255,255,255,.65); border: 1px solid var(--line);
        border-radius: 16px;
      }

      @media (max-width: 700px) {
        [data-testid="stMainBlockContainer"] {
          padding: .65rem .8rem 2rem;
        }
        .hero {
          border-radius: 22px; padding: 1.65rem 1rem 1.55rem;
          margin: 0 0 1.1rem;
        }
        .hero h1 { font-size: clamp(1.85rem, 9vw, 2.55rem); }
        .hero p { font-size: .9rem; line-height: 1.45; }
        .hero-kicker { font-size: .64rem; }
        .section-intro h2 { font-size: 1.35rem; }
        .section-intro p { font-size: .86rem; }
        div[data-testid="stForm"] {
          padding: 1rem .9rem .9rem; border-radius: 19px;
        }
        [data-testid="stWidgetLabel"] p { font-size: .88rem; }
        [data-testid="stTextInput"] input,
        [data-testid="stNumberInput"] input { min-height: 3.15rem; font-size: 16px; }
        [data-testid="stTextArea"] textarea { font-size: 16px; }
        [data-testid="stMultiSelect"] [data-baseweb="select"] { min-height: 3.1rem; }
        div[data-testid="stFormSubmitButton"] > button,
        div.stButton > button { min-height: 3.25rem; width: 100%; }
        [data-testid="stMetric"] { padding: 9px; }
        [data-testid="stMetricValue"] { font-size: 1.35rem; }
        [data-testid="stHorizontalBlock"] { gap: .55rem; }
        .small-note { font-size: .76rem; line-height: 1.5; }
      }

      @media (max-width: 380px) {
        [data-testid="stMainBlockContainer"] { padding-left: .55rem; padding-right: .55rem; }
        .hero { padding-left: .75rem; padding-right: .75rem; }
        div[data-testid="stForm"] { padding-left: .75rem; padding-right: .75rem; }
      }
    </style>
    """, unsafe_allow_html=True)

apply_style()

st.markdown("""<style>

/* Elegant editorial typography and warm café palette */
@import url('https://fonts.googleapis.com/css2?family=Cormorant+Garamond:wght@500;600;700&family=Lato:wght@400;700&display=swap');
html, body, [class*="css"], input, textarea, button { font-family: 'Lato', sans-serif !important; }
.stApp { background: linear-gradient(145deg,#fcf7ef,#f3e8d9) !important; color:#46372f; }
h1,h2,h3,h4,.hero h1 { font-family:'Cormorant Garamond', Georgia, serif !important; font-weight:700 !important; }
.hero { background:linear-gradient(120deg,#4d342c,#795044 65%,#a16c50) !important; border:1px solid #c8a98b; border-radius:22px !important; }
.hero h1 { font-size:clamp(2.5rem,6vw,4rem) !important; letter-spacing:0 !important; }
.section-intro h2 { font-size:2rem !important; }
div[data-testid="stForm"] { background:#fffdf8 !important; }
[data-testid="stWidgetLabel"] p { color:#523b31 !important; }
[data-testid="stTextInput"] input, [data-testid="stTextArea"] textarea,
[data-testid="stNumberInput"] input { background:#fffdf9 !important; color:#342820 !important; }
div[data-testid="stButton"] > button, div[data-testid="stFormSubmitButton"] > button {
 border-radius:12px; border-color:#d6bca5; }
div[data-testid="stButton"] > button[kind="primary"] { background:#77503d; color:white; }
.small-note { color:#846e60 !important; }

.st-key-topping_0 button {
 background-image:url("data:image/svg+xml;base64,PHN2ZyB4bWxucz0iaHR0cDovL3d3dy53My5vcmcvMjAwMC9zdmciIHZpZXdCb3g9IjAgMCAyMTAgMTU1Ij48cmVjdCB3aWR0aD0iMjEwIiBoZWlnaHQ9IjE1NSIgcng9IjE2IiBmaWxsPSIjZjllM2UyIi8+PGVsbGlwc2UgY3g9IjEwNSIgY3k9IjEzMyIgcng9IjU3IiByeT0iOCIgZmlsbD0iIzgwNmM2MCIgb3BhY2l0eT0iLjEyIi8+PGcgdHJhbnNmb3JtPSJ0cmFuc2xhdGUoNzUgMzcpIHJvdGF0ZSgtMTUgNDUgNDUpIj48cGF0aCBkPSJNMTIgMjUgQy00IDQ3IDIzIDg3IDQ1IDEwMyBDNjcgODcgOTQgNDcgNzggMjUgUTYzIDkgNDUgMjIgUTI3IDkgMTIgMjUiIGZpbGw9IiNjOTRkNTUiIHN0cm9rZT0iI2EzM2I0MiIgc3Ryb2tlLXdpZHRoPSIyIi8+PHBhdGggZD0iTTQ1IDIzIEwyMyA4IDM1IDI4IDEwIDI0IDMyIDM3IDQ1IDMwIDU5IDM4IDgxIDIyIDU1IDI2IDY1IDdaIiBmaWxsPSIjNTU3YjU0Ii8+PGcgZmlsbD0iI2ZmZTNhMyI+PGVsbGlwc2UgY3g9IjI0IiBjeT0iNDQiIHJ4PSIyIiByeT0iNCIvPjxlbGxpcHNlIGN4PSI0MyIgY3k9IjQ5IiByeD0iMiIgcnk9IjQiLz48ZWxsaXBzZSBjeD0iNjQiIGN5PSI0NCIgcng9IjIiIHJ5PSI0Ii8+PGVsbGlwc2UgY3g9IjMyIiBjeT0iNjQiIHJ4PSIyIiByeT0iNCIvPjxlbGxpcHNlIGN4PSI1MyIgY3k9IjY4IiByeD0iMiIgcnk9IjQiLz48ZWxsaXBzZSBjeD0iNDQiIGN5PSI4NSIgcng9IjIiIHJ5PSI0Ii8+PC9nPjwvZz48L3N2Zz4=") !important;
 background-size:100% 112px !important;
 background-position:center top !important;
 background-repeat:no-repeat !important;
 min-height:155px !important; padding:116px 5px 8px !important;
 border-radius:15px !important; border:2px solid #e2cdb9 !important;
 color:#50382e !important; background-color:#fffaf4 !important;
}
.st-key-topping_0 button[kind="primary"] {
 border:3px solid #895b40 !important; background-color:#f2dfca !important;
 box-shadow:0 0 0 2px #d8b79a !important;
}

.st-key-topping_1 button {
 background-image:url("data:image/svg+xml;base64,PHN2ZyB4bWxucz0iaHR0cDovL3d3dy53My5vcmcvMjAwMC9zdmciIHZpZXdCb3g9IjAgMCAyMTAgMTU1Ij48cmVjdCB3aWR0aD0iMjEwIiBoZWlnaHQ9IjE1NSIgcng9IjE2IiBmaWxsPSIjZTZlOWY1Ii8+PGVsbGlwc2UgY3g9IjEwNSIgY3k9IjEzMyIgcng9IjU3IiByeT0iOCIgZmlsbD0iIzgwNmM2MCIgb3BhY2l0eT0iLjEyIi8+PGcgc3Ryb2tlPSIjNDA1MTdhIiBzdHJva2Utd2lkdGg9IjIiPjxjaXJjbGUgY3g9IjEwMCIgY3k9IjY2IiByPSIyOCIgZmlsbD0iIzYzNzZhMyIvPjxjaXJjbGUgY3g9IjE0NCIgY3k9Ijc4IiByPSIyOSIgZmlsbD0iIzUyNjc4ZSIvPjxjaXJjbGUgY3g9Ijc2IiBjeT0iOTQiIHI9IjI4IiBmaWxsPSIjNzI4NmIxIi8+PGNpcmNsZSBjeD0iMTE3IiBjeT0iMTA4IiByPSIzMCIgZmlsbD0iIzUyNmI5OSIvPjwvZz48ZyBmaWxsPSIjMzU0NzZiIj48cGF0aCBkPSJNOTQgNDdsNyA1IDgtNS0zIDkgNSA2LTEwLTEtNiA2LTEtMTAtOC00eiIvPjxwYXRoIGQ9Ik0xMzcgNTlsOCA1IDgtNC0zIDkgNCA3LTktMi03IDYgMS0xMC04LTV6Ii8+PHBhdGggZD0iTTY4IDc1bDggNSA4LTQtMyA5IDQgNy05LTItNyA2IDEtMTAtOC01eiIvPjxwYXRoIGQ9Ik0xMDkgODhsOCA1IDgtNC0zIDkgNCA3LTktMi03IDYgMS0xMC04LTV6Ii8+PC9nPjwvc3ZnPg==") !important;
 background-size:100% 112px !important;
 background-position:center top !important;
 background-repeat:no-repeat !important;
 min-height:155px !important; padding:116px 5px 8px !important;
 border-radius:15px !important; border:2px solid #e2cdb9 !important;
 color:#50382e !important; background-color:#fffaf4 !important;
}
.st-key-topping_1 button[kind="primary"] {
 border:3px solid #895b40 !important; background-color:#f2dfca !important;
 box-shadow:0 0 0 2px #d8b79a !important;
}

.st-key-topping_2 button {
 background-image:url("data:image/svg+xml;base64,PHN2ZyB4bWxucz0iaHR0cDovL3d3dy53My5vcmcvMjAwMC9zdmciIHZpZXdCb3g9IjAgMCAyMTAgMTU1Ij48cmVjdCB3aWR0aD0iMjEwIiBoZWlnaHQ9IjE1NSIgcng9IjE2IiBmaWxsPSIjZjRlM2NjIi8+PGVsbGlwc2UgY3g9IjEwNSIgY3k9IjEzMyIgcng9IjU3IiByeT0iOCIgZmlsbD0iIzgwNmM2MCIgb3BhY2l0eT0iLjEyIi8+PGcgZmlsbD0iI2M4OTU1OSIgc3Ryb2tlPSIjYTU2ZDM5IiBzdHJva2Utd2lkdGg9IjIiPjxwYXRoIGQ9Ik01NyA3MmwyNy0yMCAyNSAxMi0zIDI5LTMwIDEzLTI0LTEzeiIvPjxwYXRoIGQ9Ik0xMTIgNTVsMjQtMTIgMjcgMjAtNSAyNy0zMCA1LTE5LTE5eiIvPjxwYXRoIGQ9Ik04OCAxMDVsMjYtMTUgMzAgMTUtNyAyNC0zNSA0LTE5LTE0eiIvPjxwYXRoIGQ9Ik00OSAxMTJsMTUtOSAxNyA5LTMgMTUtMTkgNHoiLz48L2c+PGcgZmlsbD0iI2U5YmM4MCI+PGNpcmNsZSBjeD0iNzYiIGN5PSI3MyIgcj0iMyIvPjxjaXJjbGUgY3g9IjkyIiBjeT0iODEiIHI9IjMiLz48Y2lyY2xlIGN4PSIxMzciIGN5PSI2NyIgcj0iMyIvPjxjaXJjbGUgY3g9IjEyMyIgY3k9Ijc3IiByPSIzIi8+PGNpcmNsZSBjeD0iMTA5IiBjeT0iMTEzIiByPSIzIi8+PGNpcmNsZSBjeD0iMTI3IiBjeT0iMTE3IiByPSIzIi8+PC9nPjwvc3ZnPg==") !important;
 background-size:100% 112px !important;
 background-position:center top !important;
 background-repeat:no-repeat !important;
 min-height:155px !important; padding:116px 5px 8px !important;
 border-radius:15px !important; border:2px solid #e2cdb9 !important;
 color:#50382e !important; background-color:#fffaf4 !important;
}
.st-key-topping_2 button[kind="primary"] {
 border:3px solid #895b40 !important; background-color:#f2dfca !important;
 box-shadow:0 0 0 2px #d8b79a !important;
}

.st-key-topping_3 button {
 background-image:url("data:image/svg+xml;base64,PHN2ZyB4bWxucz0iaHR0cDovL3d3dy53My5vcmcvMjAwMC9zdmciIHZpZXdCb3g9IjAgMCAyMTAgMTU1Ij48cmVjdCB3aWR0aD0iMjEwIiBoZWlnaHQ9IjE1NSIgcng9IjE2IiBmaWxsPSIjZTllMGRjIi8+PGVsbGlwc2UgY3g9IjEwNSIgY3k9IjEzMyIgcng9IjU3IiByeT0iOCIgZmlsbD0iIzgwNmM2MCIgb3BhY2l0eT0iLjEyIi8+PGcgc3Ryb2tlPSIjMzcyYzMwIiBzdHJva2Utd2lkdGg9IjMiPjxlbGxpcHNlIGN4PSI5MSIgY3k9Ijc5IiByeD0iMzYiIHJ5PSIyMCIgZmlsbD0iIzQzMzgzYyIvPjxlbGxpcHNlIGN4PSI5MSIgY3k9Ijg2IiByeD0iMzYiIHJ5PSIyMCIgZmlsbD0iI2Y2ZWFkYiIvPjxlbGxpcHNlIGN4PSI5MSIgY3k9IjkyIiByeD0iMzYiIHJ5PSIyMCIgZmlsbD0iIzNiMzAzNCIvPjxlbGxpcHNlIGN4PSIxNDIiIGN5PSIxMDgiIHJ4PSIzMCIgcnk9IjE3IiBmaWxsPSIjNDMzODNjIi8+PGVsbGlwc2UgY3g9IjE0MiIgY3k9IjExNCIgcng9IjMwIiByeT0iMTciIGZpbGw9IiNmNmVhZGIiLz48ZWxsaXBzZSBjeD0iMTQyIiBjeT0iMTIwIiByeD0iMzAiIHJ5PSIxNyIgZmlsbD0iIzNiMzAzNCIvPjwvZz48ZyBmaWxsPSJub25lIiBzdHJva2U9IiM4MjcwNzEiIHN0cm9rZS13aWR0aD0iMiI+PGVsbGlwc2UgY3g9IjkxIiBjeT0iNzgiIHJ4PSIyNSIgcnk9IjEyIi8+PGVsbGlwc2UgY3g9IjE0MiIgY3k9IjEwNyIgcng9IjIwIiByeT0iMTAiLz48cGF0aCBkPSJNNzUgNzZsMzAgNW0tMjYgNCAyNC0xMm0yNSAzMyAyNCAzIi8+PC9nPjwvc3ZnPg==") !important;
 background-size:100% 112px !important;
 background-position:center top !important;
 background-repeat:no-repeat !important;
 min-height:155px !important; padding:116px 5px 8px !important;
 border-radius:15px !important; border:2px solid #e2cdb9 !important;
 color:#50382e !important; background-color:#fffaf4 !important;
}
.st-key-topping_3 button[kind="primary"] {
 border:3px solid #895b40 !important; background-color:#f2dfca !important;
 box-shadow:0 0 0 2px #d8b79a !important;
}

.st-key-topping_4 button {
 background-image:url("data:image/svg+xml;base64,PHN2ZyB4bWxucz0iaHR0cDovL3d3dy53My5vcmcvMjAwMC9zdmciIHZpZXdCb3g9IjAgMCAyMTAgMTU1Ij48cmVjdCB3aWR0aD0iMjEwIiBoZWlnaHQ9IjE1NSIgcng9IjE2IiBmaWxsPSIjZWZlNmQ1Ii8+PGVsbGlwc2UgY3g9IjEwNSIgY3k9IjEzMyIgcng9IjU3IiByeT0iOCIgZmlsbD0iIzgwNmM2MCIgb3BhY2l0eT0iLjEyIi8+PGcgZmlsbD0iI2M1OWI2NSIgc3Ryb2tlPSIjYTM3YTQ5IiBzdHJva2Utd2lkdGg9IjIiPjxwYXRoIGQ9Ik01NCA4NXExMC0zMyAzNi0yNiAxOSA3IDEzIDI5LTYgMjYtMzAgMjUtMjEtMi0xOS0yOHoiLz48cGF0aCBkPSJNMTA0IDU4cTE5LTI0IDM5LTggMjAgMTggNSAzOC0xOCAxNy0zNiA0LTE4LTEyLTgtMzR6Ii8+PHBhdGggZD0iTTEwNyAxMDVxMTYtMjUgMzktMTQgMjIgMTIgMTEgMzEtMTUgMjMtMzggMTUtMjAtOC0xMi0zMnoiLz48L2c+PGcgZmlsbD0ibm9uZSIgc3Ryb2tlPSIjOTI2ZDQzIiBzdHJva2Utd2lkdGg9IjMiIHN0cm9rZS1saW5lY2FwPSJyb3VuZCI+PHBhdGggZD0iTTY2IDk5cTE1LTE4IDI0LTMxbTI1IDlxMTMtMTMgMjItMTltLTE5IDY1cTE0LTE1IDI5LTIzIi8+PC9nPjwvc3ZnPg==") !important;
 background-size:100% 112px !important;
 background-position:center top !important;
 background-repeat:no-repeat !important;
 min-height:155px !important; padding:116px 5px 8px !important;
 border-radius:15px !important; border:2px solid #e2cdb9 !important;
 color:#50382e !important; background-color:#fffaf4 !important;
}
.st-key-topping_4 button[kind="primary"] {
 border:3px solid #895b40 !important; background-color:#f2dfca !important;
 box-shadow:0 0 0 2px #d8b79a !important;
}

</style>""", unsafe_allow_html=True)


st.markdown("""
<div class="hero">
  <h1>The Pancake Station 🥞</h1>
</div>
""", unsafe_allow_html=True)

page = st.query_params.get("page", "order")
if isinstance(page, list):
    page = page[0]

# ---------------------------------------------------------
# Kitchen dashboard
# ---------------------------------------------------------
if page == "kitchen":
    st.subheader("👩‍🍳 Kitchen dashboard")

    admin_pin = get_secret("ADMIN_PIN")
    entered_pin = st.text_input(
        "Kitchen PIN",
        type="password",
        help="Only share this PIN with the people managing orders.",
    )

    if not admin_pin:
        st.error("ADMIN_PIN is missing. Add it in Streamlit app Settings → Secrets.")
        st.stop()

    if entered_pin != admin_pin:
        st.info("Enter the kitchen PIN to view and manage orders.")
        st.stop()

    @st.fragment(run_every="5s")
    def kitchen_dashboard():
        try:
            orders = get_orders()
        except Exception as error:
            st.error(f"Could not load orders from Supabase: {error}")
            return

        pending = sum(1 for order in orders if order.get("status") == "Pending")
        preparing = sum(1 for order in orders if order.get("status") == "Preparing")
        ready = sum(1 for order in orders if order.get("status") == "Ready")
        collected = sum(1 for order in orders if order.get("status") == "Collected")

        col1, col2, col3, col4 = st.columns(4)
        col1.metric("All orders", len(orders))
        col2.metric("Pending", pending)
        col3.metric("Preparing", preparing)
        col4.metric("Ready", ready)

        st.caption("New orders are checked every 5 seconds. All times are shown in Bahrain time.")

        if not orders:
            st.info("No orders yet. New orders will appear here.")
        else:
            for order in orders:
                order_id = order["id"]
                with st.container(border=True):
                    left, right = st.columns([3, 1])
                    with left:
                        st.markdown(
                            f"**Order #{order_id:03d} · {order.get('name', 'Unknown')}**  \n"
                            f"<span class='muted'>{format_order_time(order.get('created_at'))}</span>",
                            unsafe_allow_html=True,
                        )
                        st.markdown(f"**🥞 Pancakes:** {order.get('pancakes', '-')}")
                        st.markdown(f"**📧 Email:** {order.get('email') or 'Not provided'}")
                        st.markdown(f"**🍫 Sauces:** {order.get('sauces', 'No sauce')}")
                        st.markdown(f"**🍓 Toppings:** {order.get('toppings', 'No toppings')}")
                        if order.get("notes"):
                            st.markdown(f"**📝 Notes:** {order['notes']}")

                    with right:
                        current_status = order.get("status", "Pending")
                        status_index = STATUSES.index(current_status) if current_status in STATUSES else 0
                        selected_status = st.selectbox(
                            "Order status",
                            STATUSES,
                            index=status_index,
                            key=f"status_{order_id}",
                        )
                        if selected_status != current_status:
                            try:
                                update_status(order_id, selected_status)
                                if selected_status == "Ready":
                                    try:
                                        send_ready_email(order)
                                    except Exception as email_error:
                                        st.warning(
                                            f"Order status was updated, but the email was not sent: {email_error}"
                                        )
                                st.rerun()
                            except Exception as error:
                                st.error(f"Could not update order: {error}")

                        # If the order is Ready but its email was not sent, allow a retry.
                        if (
                            current_status == "Ready"
                            and order.get("email")
                            and not order.get("ready_email_sent_at")
                        ):
                            if st.button("📧 Send / retry ready email", key=f"email_{order_id}"):
                                try:
                                    send_ready_email(order)
                                    st.success("Ready notification email sent!")
                                    st.rerun()
                                except Exception as email_error:
                                    st.error(f"Could not send the email: {email_error}")

                        if order.get("ready_email_sent_at"):
                            st.caption("📧 Ready notification sent.")

                        if st.button("Delete order", key=f"delete_{order_id}"):
                            st.session_state[f"confirm_delete_{order_id}"] = True

                        if st.session_state.get(f"confirm_delete_{order_id}", False):
                            st.warning("Delete this order permanently?")
                            yes, no = st.columns(2)
                            if yes.button("Yes, delete", key=f"yes_delete_{order_id}"):
                                try:
                                    delete_order(order_id)
                                    st.session_state.pop(f"confirm_delete_{order_id}", None)
                                    st.rerun()
                                except Exception as error:
                                    st.error(f"Could not delete order: {error}")
                            if no.button("Keep it", key=f"no_delete_{order_id}"):
                                st.session_state.pop(f"confirm_delete_{order_id}", None)
                                st.rerun()

        # Export all currently stored orders.
        output = StringIO()
        writer = csv.writer(output)
        writer.writerow(["Order", "Name", "Email", "Pancakes", "Sauces", "Toppings", "Notes", "Time", "Status"])
        for order in reversed(orders):
            writer.writerow([
                order.get("id", ""),
                order.get("name", ""),
                order.get("email", ""),
                order.get("pancakes", ""),
                order.get("sauces", ""),
                order.get("toppings", ""),
                order.get("notes", ""),
                format_order_time(order.get("created_at")),
                order.get("status", ""),
            ])

        st.download_button(
            "⬇️ Download orders as CSV",
            data=output.getvalue().encode("utf-8-sig"),
            file_name="pancake_orders.csv",
            mime="text/csv",
        )

    kitchen_dashboard()

    with st.expander("📱 Create the customer QR code", expanded=True):
        public_url = st.text_input(
            "Paste your deployed Streamlit app URL",
            placeholder="https://your-pancake-app.streamlit.app",
            help="Use the normal public app URL, not the kitchen URL.",
        )
        if public_url.strip().startswith(("https://", "http://")):
            st.image(
                qr_bytes(public_url.strip().split("?")[0]),
                caption="Customers scan this code to place an order.",
                width=230,
            )
            st.download_button(
                "⬇️ Download customer QR code",
                data=qr_bytes(public_url.strip().split("?")[0]),
                file_name="pancake_station_qr.png",
                mime="image/png",
            )
        elif public_url.strip():
            st.warning("Please enter a full URL beginning with https://")

# ---------------------------------------------------------
# Customer ordering page
# ---------------------------------------------------------

else:
    st.markdown("""
    <div class="section-intro">
      <h2>Let’s build your stack ✨</h2>
      <p>Pick your pancakes, choose your favourites, and we’ll get them ready.</p>
    </div>
    """, unsafe_allow_html=True)

    # Picture-based topping selection (outside a form for instant interaction).
    if "selected_toppings" not in st.session_state:
        st.session_state.selected_toppings = []

    def toggle_topping(topping):
        selected = st.session_state.selected_toppings
        if topping in selected:
            selected.remove(topping)
        else:
            selected.append(topping)

    name = st.text_input("Your name *", placeholder="What should we call you?")
    email = st.text_input("Email address *", placeholder="you@example.com", help="We’ll email you when your order is ready.")

    pancakes = st.number_input(
        "How many pancakes would you like?",
        min_value=1, max_value=6, value=3, step=1,
        help="Choose between 1 and 6 pancakes.",
    )

    sauces = st.multiselect(
        "Choose your sauce(s)", SAUCES,
        placeholder="Tap to choose your sauces",
    )

    st.markdown("**Choose your toppings**")
    for i, topping in enumerate(TOPPINGS):
        if i % 2 == 0:
            row = st.columns(2)
        with row[i % 2]:
            with st.container(key=f"topping_{i}"):
                st.button(
                    topping,
                    key=f"choose_topping_{i}",
                    type="primary" if topping in st.session_state.selected_toppings else "secondary",
                    use_container_width=True,
                    on_click=toggle_topping,
                    args=(topping,),
                )
    toppings = list(st.session_state.selected_toppings)

    notes = st.text_area(
        "Special instructions (optional)",
        placeholder="Allergies, sauce on the side, or anything else we should know…",
        max_chars=250,
    )
    submitted = st.button(
        "🥞  Place my order", type="primary", use_container_width=True,
    )

    if submitted:
        if not name.strip():
            st.error("Please enter your name so the kitchen knows who the order belongs to.")
        elif "@" not in email.strip() or "." not in email.strip().split("@")[-1]:
            st.error("Please enter a valid email address so we can notify you when your order is ready.")
        else:
            try:
                order_id = add_order(name, email, pancakes, sauces, toppings, notes)
                st.session_state["last_order_id"] = order_id
                st.session_state["last_order_name"] = name.strip()
                st.session_state.selected_toppings = []
            except Exception as error:
                st.error(
                    "Sorry, we couldn't save your order. Please try again or tell "
                    f"someone at the pancake station. Details: {error}"
                )

    if st.session_state.get("last_order_id"):
        st.success(
            f"Your order has been received! "
            f"Your order number is #{st.session_state['last_order_id']:03d}. "
            "Please wait for the kitchen to prepare it."
        )
        st.caption("If you need to change your order, please tell someone at the pancake station.")

    st.markdown("---")
    st.markdown(
    """
    <p class="small-note">Made with ❤️</p>
    <p class="small-note">By Sara & Fatima</p>
    """,
    unsafe_allow_html=True
)
