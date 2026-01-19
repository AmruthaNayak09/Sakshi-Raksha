# dashboard.py
import streamlit as st
import requests
import pandas as pd
from datetime import datetime
from streamlit_autorefresh import st_autorefresh   # ✅ correct import

API_URL = "http://127.0.0.1:8000/dashboard"

st.set_page_config(page_title="SakhiRaksha - Command Center", layout="wide")
st.title("🛡️ SakhiRaksha — Command Dashboard")

# 🔄 Auto refresh every 5 seconds
st_autorefresh(interval=5000, limit=None, key="fresher")

# Fetch data
try:
    resp = requests.get(API_URL, timeout=3)
    data = resp.json()
except Exception as e:
    st.error("❌ Cannot reach backend. Make sure FastAPI is running.\nError: " + str(e))
    st.stop()

col1, col2 = st.columns([2, 1])

with col1:
    st.subheader("Recent Alerts (auto-refresh every 5s)")
    alerts = data.get("alerts", [])
    if alerts:
        df_alerts = pd.DataFrame(alerts)
        df_alerts['time'] = pd.to_datetime(df_alerts['time'])

        if "extra_info" in df_alerts.columns:
            df_alerts = df_alerts[["id", "soldier_id", "type", "extra_info", "time"]]
        else:
            df_alerts = df_alerts[["id", "soldier_id", "type", "time"]]

        st.dataframe(df_alerts, use_container_width=True, height=400)
    else:
        st.info("No alerts yet.")

with col2:
    st.subheader("Buddy Check-ins (auto-refresh)")
    buddies = data.get("buddy_status", [])
    if buddies:
        df_bud = pd.DataFrame(buddies)
        df_bud['time'] = pd.to_datetime(df_bud['time'])
        df_bud = df_bud[["id", "soldier_id", "status", "time"]]
        st.dataframe(df_bud, use_container_width=True, height=400)
    else:
        st.info("No buddy check-ins yet.")

st.markdown("---")
st.caption("🔄 Data auto-refreshes every 5 seconds")
