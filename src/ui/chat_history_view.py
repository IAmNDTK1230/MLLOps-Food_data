"""Explicit consent and per-code local history; no browser URL credentials."""

import sqlite3

import streamlit as st

from src.ui import chat_store


def controls(scope):
    with st.expander("Lịch sử và phản hồi trên máy này"):
        consent = st.checkbox("Tôi đồng ý lưu câu hỏi, câu trả lời và trích dẫn trên máy này", key="chat_history_consent")
        st.caption("Tùy chọn, lưu cục bộ; không gửi cloud hoặc dùng huấn luyện. Không nhập secrets/dữ liệu cá nhân. Mã riêng cần được giữ kín và không nằm trong URL.")
        code = st.text_input("Mã riêng để lưu/khôi phục lịch sử (ít nhất 16 ký tự)", type="password", key="chat_history_code", max_chars=128)
        active = consent and len(code) >= 16
        if st.button("Khôi phục lịch sử trong phạm vi này", disabled=not active):
            try:
                turns = chat_store.load_turns(code, scope)
                messages = []
                for turn in turns:
                    messages.extend([{"role": "user", "content": turn["question"]},
                                     {"role": "assistant", "content": turn["result"]["answer"], "result": turn["result"], "turn_id": turn["id"]}])
                st.session_state["cross_chat_messages"] = messages
                st.session_state["cross_chat_state"] = turns[-1]["result"].get("conversation_state", {}) if turns else {}
                st.caption("Đã đọc lịch sử phù hợp với mã và phạm vi." if turns else "Chưa có lịch sử phù hợp.")
            except (ValueError, OSError, sqlite3.Error):
                st.warning("Chưa thể đọc lịch sử cục bộ.")
    return (code, scope) if active else None


def feedback(message, identity):
    if not identity or not message.get("turn_id"):
        return
    turn = message["turn_id"]
    with st.form("chat_feedback_" + turn):
        vote = st.feedback("thumbs", key="chat_vote_" + turn)
        correction = st.text_area("Đề xuất chỉnh sửa (không sửa dataset/ground truth gốc)", max_chars=2000, key="chat_correction_" + turn)
        if st.form_submit_button("Lưu phản hồi"):
            if vote is None:
                st.info("Chọn hữu ích hoặc chưa hữu ích trước khi lưu.")
            else:
                try:
                    chat_store.save_feedback(*identity, turn, vote == 1, correction)
                    st.success("Đã lưu phản hồi cục bộ.")
                except (ValueError, PermissionError, OSError, sqlite3.Error):
                    st.warning("Chưa thể lưu phản hồi; dữ liệu gốc không thay đổi.")
