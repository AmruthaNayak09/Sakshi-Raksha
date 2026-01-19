import streamlit as st
import requests
import pandas as pd
import time

API_URL = "http://127.0.0.1:8000/dashboard"

st.set_page_config(page_title="SakhiRaksha Commander Dashboard", layout="wide")

st.title("🛡️ SakhiRaksha - Commander Dashboard")

# Auto-refresh interval (seconds)
refresh_rate = 5

placeholder = st.empty()

while True:
    try:
        resp = requests.get(API_URL, timeout=5)
        data = resp.json()
    except Exception as e:
        st.error(f"❌ Could not connect to FastAPI backend: {e}")
        time.sleep(refresh_rate)
        continue

    with placeholder.container():
        col1, col2 = st.columns(2)

        # Alerts table
        with col1:
            st.subheader("⚠️ Recent Alerts")
            if data.get("alerts"):
                alerts_df = pd.DataFrame(data["alerts"])
                alerts_df["time"] = pd.to_datetime(alerts_df["time"])
                st.dataframe(alerts_df, use_container_width=True)
            else:
                st.info("No alerts yet.")

        # Buddy status table
        with col2:
            st.subheader("👥 Buddy Check-in Status")
            if data.get("buddy_status"):
                buddy_df = pd.DataFrame(data["buddy_status"])
                buddy_df["time"] = pd.to_datetime(buddy_df["time"])
                st.dataframe(buddy_df, use_container_width=True)
            else:
                st.info("No buddy check-ins yet.")

        st.caption(f"⏳ Auto-refreshing every {refresh_rate} seconds...")

    time.sleep(refresh_rate)
