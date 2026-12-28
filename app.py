import csv
from datetime import datetime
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
