"""Opt-in operator-only live Qwen transport; never presented as RAG evidence."""

import json
import os

import requests
import streamlit as st


def render():
    if os.getenv("FOODY_AI_QWEN_STREAMING_ENABLED") != "true":
        return
    with st.expander("Qwen trực tiếp — thử nghiệm streaming cho operator"):
        st.caption("Đầu ra model trực tiếp, không phải kết luận RAG/SQL đã kiểm chứng. Không nhập dữ liệu cá nhân hoặc secrets.")
        with st.form("operator_qwen_stream"):
            token = st.text_input("Operator token", type="password")
            question = st.text_area("Câu hỏi ngắn", max_chars=2000)
            submitted = st.form_submit_button("Stream Qwen")
        if submitted and token and question.strip():
            base = os.getenv("FOODY_BACKEND_URL", "http://rag-backend:8000" if os.path.exists("/.dockerenv") else "http://localhost:8000")
            def chunks():
                with requests.post(base + "/model/stream", json={"question": question, "max_tokens": 64},
                                   headers={"Authorization": "Bearer " + token}, stream=True, timeout=(3, 50)) as response:
                    response.raise_for_status()
                    for line in response.iter_lines(chunk_size=1, decode_unicode=True):
                        if line.startswith("data:"):
                            data = json.loads(line[5:])
                            if data["type"] == "error":
                                raise ValueError("stream incomplete")
                            if data["type"] == "delta":
                                yield data["text"]
            try:
                st.write_stream(chunks())
            except (requests.RequestException, ValueError, KeyError):
                st.warning("Stream chưa hoàn tất. Nội dung đã hiện chỉ là đầu ra model chưa kiểm chứng.")
