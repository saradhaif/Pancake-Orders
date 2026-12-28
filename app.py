import csv
import smtplib
import ssl
from email.message import EmailMessage
from datetime import datetime, timezone
from io import BytesIO, StringIO
from zoneinfo import ZoneInfo
import textwrap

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
    "Nutella", "Milk chocolate", "White chocolate", "Maple syrup",
    "Caramel", "Strawberry sauce", "Lotus/Biscoff sauce",
]
TOPPINGS = [
    "Strawberries", "Banana", "Blueberries", "Oreo",
    "Chocolate chips", "Sprinkles", "Crushed nuts",
    "Whipped cream", "Marshmallows", "Lotus/Biscoff crumbs",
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
    message.set_content(textwrap.dedent(f"""\
    Hi {order.get('name', 'there')}! 🥞
    
    Your pancake order #{order.get('id')} is READY! 🎉
    
    Your freshly made pancakes are waiting for you at The Pancake Station.
    
    Please come and collect your order. We hope you enjoy every bite! 🤎
    
    Happy New Year! ✨
    
    The Pancake Station
    """))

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
      .stApp {
        background: linear-gradient(145deg, #fff9f1 0%, #fff1e5 55%, #f8e7d7 100%);
        color: #4d3027;
      }
      html, body, [class*="css"] { font-family: 'DM Sans', sans-serif; }
      .main .block-container { max-width: 1050px; padding-top: 1.7rem; padding-bottom: 3rem; }
      h1, h2, h3 { color: #623b2d !important; }
      .hero {
        background: linear-gradient(120deg, #6d4030, #9b6248);
        padding: 2rem 1.5rem; border-radius: 24px; color: #fffaf4;
        text-align: center; box-shadow: 0 12px 30px rgba(91, 54, 39, .14);
        margin-bottom: 1.3rem;
      }
      .hero h1 { color: #fffaf4 !important; font-family: 'Playfair Display', serif;
        font-size: clamp(2rem, 5vw, 3.2rem); margin: 0; }
      .hero p { color: #f8e8d9; margin: .45rem 0 0; font-size: 1.03rem; }
      .muted { color: #8c7063; font-size: .88rem; }
      div.stButton > button[kind="primary"] {
        background: #754633; border: 0; color: white; border-radius: 12px;
        min-height: 2.8rem; font-weight: 700;
      }
      div.stButton > button[kind="primary"]:hover { background: #5f382a; color: white; }
      div[data-testid="stForm"] {
        background: rgba(255,255,255,.82); border: 1px solid #efd9c8;
        border-radius: 18px; padding: 1.2rem;
      }
      [data-testid="stMetric"] {
        background: rgba(255,255,255,.8); border: 1px solid #efd9c8;
        padding: 12px; border-radius: 14px;
      }
      .small-note { color: #8c7063; font-size: .82rem; }
    </style>
    """, unsafe_allow_html=True)


apply_style()

st.markdown("""
<div class="hero">
  <h1>🥞 The Pancake Station</h1>
  <p>Fresh pancakes, your favourite toppings, and a little New Year's magic ✨</p>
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
    st.markdown("### Place your order")
    st.write("Choose what you would like. You can select more than one sauce and topping.")
    st.caption("Enter your email address so we can let you know when your pancakes are ready.")

    with st.form("pancake_order_form", clear_on_submit=True):
        name = st.text_input("Your name *", placeholder="e.g. Sara")
        email = st.text_input("Your email address *", placeholder="e.g. sara@gmail.com")
        pancakes = st.number_input(
            "Number of pancakes *",
            min_value=1,
            max_value=30,
            value=3,
            step=1,
        )
        sauces = st.multiselect(
            "Choose your sauce(s)",
            SAUCES,
            placeholder="Select one or more sauces",
        )
        toppings = st.multiselect(
            "Choose your toppings",
            TOPPINGS,
            placeholder="Select as many as you like",
        )
        notes = st.text_area(
            "Special instructions (optional)",
            placeholder="e.g. No nuts, sauce on the side, separate toppings...",
            max_chars=250,
        )
        submitted = st.form_submit_button(
            "🥞 Submit my order",
            type="primary",
            use_container_width=True,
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
            except Exception as error:
                st.error(
                    "Sorry, we couldn't save your order. Please try again or tell "
                    f"someone at the pancake station. Details: {error}"
                )

    if st.session_state.get("last_order_id"):
        st.success(
            f"Your order has been received, {st.session_state['last_order_name']}! "
            f"Your order number is #{st.session_state['last_order_id']:03d}. "
            "Please wait for the kitchen to prepare it."
        )
        st.caption("If you need to change your order, please tell someone at the pancake station.")

    st.markdown("---")
    st.markdown(
        "<p class='small-note'>Made with 🥞 for a sweet New Year's Eve. "
        "Please submit one order per person.</p>",
        unsafe_allow_html=True,
    )
