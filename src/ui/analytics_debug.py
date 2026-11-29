"""Operator-verified lookup; never reads or autofills a server secret."""

import os

import requests
import streamlit as st


def render():
    with st.expander("Chẩn đoán truy vấn — chỉ operator"):
        with st.form("analytics_debug"):
            identifier = st.text_input("Request ID", max_chars=32)
            token = st.text_input("Operator authorization", type="password")
            submit = st.form_submit_button("Tra cứu trace")
        if submit:
            base = os.getenv("FOODY_BACKEND_URL", "http://rag-backend:8000" if os.path.exists('/.dockerenv') else "http://localhost:8000")
            if len(identifier) != 32 or any(c not in '0123456789abcdef' for c in identifier):
                st.info("Request ID cần đúng 32 ký tự hex.")
                return
            try:
                response = requests.get(base + "/analytics/traces/" + identifier, headers={"Authorization": "Bearer " + token}, timeout=(3, 5))
                response.raise_for_status()
                st.json(response.json())
            except (requests.RequestException, ValueError):
                st.warning("Không có quyền hoặc trace không còn khả dụng.")
