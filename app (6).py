import os
import sqlite3
from datetime import datetime
from zoneinfo import ZoneInfo
from urllib.parse import urlencode

import streamlit as st
import qrcode

# ---------------------------------------------------------
# The Pancake Station — New Year's Eve ordering app
# ---------------------------------------------------------
st.set_page_config(
    page_title="The Pancake Station 🥞",
    page_icon="🥞",
    layout="wide",
    initial_sidebar_state="collapsed",
)

DB_PATH = os.environ.get("PANCAKE_DB_PATH", "pancake_orders.db")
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


def connect_db():
    conn = sqlite3.connect(DB_PATH, timeout=20, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("""
        CREATE TABLE IF NOT EXISTS orders (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            pancakes INTEGER NOT NULL,
            sauces TEXT NOT NULL,
            toppings TEXT NOT NULL,
            notes TEXT,
            created_at TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'Pending'
        )
    """)
    conn.commit()
    return conn


def now_bahrain():
    return datetime.now(BAHRAIN_TZ).strftime("%d %b %Y, %I:%M:%S %p")


def get_orders():
    with connect_db() as conn:
        return conn.execute(
            "SELECT * FROM orders ORDER BY id DESC"
        ).fetchall()


def update_status(order_id, status):
    with connect_db() as conn:
        conn.execute("UPDATE orders SET status = ? WHERE id = ?", (status, order_id))
        conn.commit()


def delete_order(order_id):
    with connect_db() as conn:
        conn.execute("DELETE FROM orders WHERE id = ?", (order_id,))
        conn.commit()


def add_order(name, pancakes, sauces, toppings, notes):
    with connect_db() as conn:
        cursor = conn.execute(
            """INSERT INTO orders
               (name, pancakes, sauces, toppings, notes, created_at, status)
               VALUES (?, ?, ?, ?, ?, ?, 'Pending')""",
            (
                name.strip(),
                int(pancakes),
                ", ".join(sauces) if sauces else "No sauce",
                ", ".join(toppings) if toppings else "No toppings",
                notes.strip(),
                now_bahrain(),
            ),
        )
        conn.commit()
        return cursor.lastrowid


def _qr_bytes(qr_image):
    from io import BytesIO
    buffer = BytesIO()
    qr_image.save(buffer, format="PNG")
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
      .section-card {
        background: rgba(255,255,255,.82); border: 1px solid #efd9c8;
        padding: 1.1rem 1.2rem; border-radius: 18px; margin: .6rem 0 1rem;
      }
      .order-card {
        background: #fffdf9; border: 1px solid #ead5c4; border-radius: 16px;
        padding: 1rem 1.1rem; margin: .65rem 0;
      }
      .order-title { font-size: 1.12rem; font-weight: 800; color: #623b2d; }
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

params = st.query_params
page = params.get("page", "order")
if isinstance(page, list):
    page = page[0]

st.markdown("""
<div class="hero">
  <h1>🥞 The Pancake Station</h1>
  <p>Fresh pancakes, your favourite toppings, and a little New Year's magic ✨</p>
</div>
""", unsafe_allow_html=True)

if page == "kitchen":
    st.subheader("👩‍🍳 Kitchen dashboard")
    admin_pin = st.secrets.get("ADMIN_PIN", os.environ.get("ADMIN_PIN", ""))
    entered_pin = st.text_input("Kitchen PIN", type="password", help="Set ADMIN_PIN in Streamlit Secrets before sharing the app.")

    if not admin_pin:
        st.warning("Set ADMIN_PIN in your Streamlit app's Secrets before using the kitchen dashboard.")
        st.stop()
    if entered_pin != admin_pin:
        st.info("Enter the kitchen PIN to view and manage orders.")
        st.stop()

    # The dashboard reruns periodically so new orders appear without manual refresh.
    @st.fragment(run_every="5s")
    def kitchen_dashboard():
        orders = get_orders()
        pending = sum(1 for o in orders if o["status"] == "Pending")
        preparing = sum(1 for o in orders if o["status"] == "Preparing")
        ready = sum(1 for o in orders if o["status"] == "Ready")
        collected = sum(1 for o in orders if o["status"] == "Collected")

        m1, m2, m3, m4 = st.columns(4)
        m1.metric("All orders", len(orders))
        m2.metric("Pending", pending)
        m3.metric("Preparing", preparing)
        m4.metric("Ready", ready)

        st.caption("This page checks for new orders every 5 seconds. Times are Bahrain time.")

        if not orders:
            st.info("No orders yet. New orders will appear here.")
            return

        status_options = ["Pending", "Preparing", "Ready", "Collected"]
        for order in orders:
            with st.container(border=True):
                left, right = st.columns([3, 1])
                with left:
                    st.markdown(
                        f"**Order #{order['id']:03d} · {order['name']}**  \n"
                        f"<span class='muted'>{order['created_at']}</span>",
                        unsafe_allow_html=True,
                    )
                    st.markdown(f"**🥞 Pancakes:** {order['pancakes']}")
                    st.markdown(f"**🍫 Sauces:** {order['sauces']}")
                    st.markdown(f"**🍓 Toppings:** {order['toppings']}")
                    if order["notes"]:
                        st.markdown(f"**📝 Notes:** {order['notes']}")
                with right:
                    current_index = status_options.index(order["status"]) if order["status"] in status_options else 0
                    new_status = st.selectbox(
                        "Order status",
                        status_options,
                        index=current_index,
                        key=f"status_{order['id']}",
                    )
                    if new_status != order["status"]:
                        update_status(order["id"], new_status)
                        st.rerun()
                    if st.button("Delete order", key=f"delete_{order['id']}", type="secondary"):
                        st.session_state[f"confirm_delete_{order['id']}"] = True
                    if st.session_state.get(f"confirm_delete_{order['id']}", False):
                        st.warning("Delete this order permanently?")
                        yes, no = st.columns(2)
                        if yes.button("Yes, delete", key=f"yes_delete_{order['id']}"):
                            delete_order(order["id"])
                            st.session_state.pop(f"confirm_delete_{order['id']}", None)
                            st.rerun()
                        if no.button("Keep it", key=f"no_delete_{order['id']}"):
                            st.session_state.pop(f"confirm_delete_{order['id']}", None)
                            st.rerun()

        csv_lines = ["Order,Name,Pancakes,Sauces,Toppings,Notes,Time,Status"]
        for o in reversed(orders):
            fields = [str(o["id"]), o["name"], str(o["pancakes"]), o["sauces"],
                      o["toppings"], o["notes"] or "", o["created_at"], o["status"]]
            escaped = ['"' + x.replace('"', '""') + '"' for x in fields]
            csv_lines.append(",".join(escaped))
        st.download_button(
            "⬇️ Download orders as CSV",
            data="\n".join(csv_lines).encode("utf-8-sig"),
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
            qr_image = qrcode.make(public_url.strip().split("?")[0])
            st.image(qr_image, caption="Customers scan this code to place an order.", width=230)
            st.download_button(
                "⬇️ Download customer QR code",
                data=_qr_bytes(qr_image),
                file_name="pancake_station_qr.png",
                mime="image/png",
            )
        elif public_url.strip():
            st.warning("Please enter a full URL beginning with https://")

else:
    st.markdown("### Place your order")
    st.write("Choose what you would like. You can select more than one sauce and topping.")
    with st.form("pancake_order_form", clear_on_submit=True):
        name = st.text_input("Your name *", placeholder="e.g. Sara")
        pancakes = st.number_input("Number of pancakes *", min_value=1, max_value=30, value=3, step=1)
        sauces = st.multiselect("Choose your sauce(s)", SAUCES, placeholder="Select one or more sauces")
        toppings = st.multiselect("Choose your toppings", TOPPINGS, placeholder="Select as many as you like")
        notes = st.text_area(
            "Special instructions (optional)",
            placeholder="e.g. No nuts, sauce on the side, separate toppings...",
            max_chars=250,
        )
        submitted = st.form_submit_button("🥞 Submit my order", type="primary", use_container_width=True)

    if submitted:
        if not name.strip():
            st.error("Please enter your name so the kitchen knows who the order belongs to.")
        else:
            order_id = add_order(name, pancakes, sauces, toppings, notes)
            st.session_state["last_order_id"] = order_id
            st.session_state["last_order_name"] = name.strip()

    if st.session_state.get("last_order_id"):
        st.success(
            f"Your order has been received, {st.session_state['last_order_name']}! "
            f"Your order number is #{st.session_state['last_order_id']:03d}. "
            "Please wait for the kitchen to prepare it."
        )
        st.caption("If you need to change your order, please tell someone at the pancake station.")

    st.markdown("---")
    st.markdown("<p class='small-note'>Made with 🥞 for a sweet New Year's Eve. Please submit one order per person.</p>", unsafe_allow_html=True)
