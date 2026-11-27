"""Customer-facing three-restaurant Ordering Web for the local thesis demo."""

import hashlib
import json
import os
import re
import unicodedata
from datetime import datetime
from decimal import Decimal
from html import escape
from pathlib import Path
from uuid import uuid4
from zoneinfo import ZoneInfo

import requests
import streamlit as st

from src.ui.ordering_redesign import CSS, DARK_CSS
from src.ui.ordering_styles import apply_ordering_styles

BASE = os.getenv("FOODY_ORDERING_API_URL", "http://rag-backend:8000").rstrip("/")


class APIError(ValueError):
    def __init__(self, message, status=None):
        super().__init__(message)
        self.status = status


def api_call(method, path, *, payload=None, headers=None):
    try:
        response = requests.request(
            method, BASE + path, json=payload, headers=headers, timeout=(5, 30)
        )
        try:
            body = response.json()
        except ValueError:
            raise APIError(
                "Máy chủ trả phản hồi không hợp lệ. Giỏ hàng được giữ nguyên; hãy thử lại."
            ) from None
        if response.status_code >= 400:
            detail = body.get("detail") if isinstance(body, dict) else None
            raise ValueError(
                detail
                if response.status_code < 500 and isinstance(detail, str)
                else "Chưa thể xử lý yêu cầu. Kiểm tra thông tin hoặc thử lại; giỏ hàng được giữ nguyên.",
                response.status_code,
            )
        return body
    except requests.RequestException as error:
        raise ValueError(
            "Không kết nối được dịch vụ đặt món. Giỏ hàng được giữ nguyên; hãy thử lại."
        ) from error


def money(value):
    return f"{Decimal(str(value)):,.0f} ₫".replace(",", ".")


def local_time(value):
    """Convert aware PostgreSQL timestamps; never guess a Snowflake NTZ timezone."""
    if not value:
        return "—"
    stamp = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    if stamp.tzinfo is None:
        return stamp.strftime("%d/%m/%Y %H:%M") + " (chưa xác định múi giờ)"
    return stamp.astimezone(ZoneInfo("Asia/Ho_Chi_Minh")).strftime("%d/%m/%Y %H:%M")


def _image(restaurant_id, name="cover"):
    folder = {"2642": "chickenplus", "1803": "aztea", "145": "starbucks"}.get(str(restaurant_id))
    text = unicodedata.normalize("NFKD", name.replace("đ", "d").replace("Đ", "D"))
    slug = re.sub(
        "[^a-z0-9]+", "-", "".join(c for c in text if not unicodedata.combining(c)).lower()
    ).strip("-")
    path = Path(__file__).resolve().parent / "assets" / "ordering" / str(folder) / (slug + ".jpg")
    if path.is_file():
        st.image(str(path), use_container_width=True)
        return True
    return False


def _validate_customer(name, phone, address):
    if len(name.strip()) < 2 or len(address.strip()) < 5:
        return "Vui lòng nhập họ tên (ít nhất 2 ký tự) và địa chỉ giao hàng (ít nhất 5 ký tự)."
    if not re.fullmatch(r"(?:0\d{9}|\+84\d{9})", re.sub(r"[\s.()-]", "", phone)):
        return "Số điện thoại Việt Nam cần 10 chữ số bắt đầu bằng 0 hoặc +84 và 9 chữ số."
    return None


def _finish_pending():
    pending = st.session_state["ordering_pending"]
    try:
        with st.spinner("Đang xác nhận đơn hàng…"):
            result = api_call(
                "POST",
                "/ordering/orders",
                payload=pending["payload"],
                headers={"Idempotency-Key": pending["key"]},
            )
    except ValueError as error:
        if isinstance(error, APIError) and error.status in {400, 401, 403, 404, 409, 422}:
            st.session_state.pop("ordering_pending", None)
            st.query_params.pop("checkout_key", None)
            raise
        st.session_state["ordering_submit_error"] = str(error)
        st.rerun()
    if (
        not isinstance(result, dict)
        or not result.get("order_id")
        or result.get("source") != "live_web"
    ):
        raise ValueError("Chưa nhận được xác nhận đơn hợp lệ. Hãy thử lại cùng yêu cầu đang chờ.")
    st.session_state["ordering_order_id"] = result["order_id"]
    st.session_state["ordering_confirmation"] = result
    st.session_state["ordering_cart"] = {}
    st.session_state.pop("ordering_pending", None)
    st.session_state.pop("ordering_submit_error", None)
    st.query_params.pop("checkout_key", None)
    st.session_state.pop("ordering_review_result", None)
    st.query_params["order"] = result["order_id"]
    st.rerun()


def _variant_label(value):
    return "Phần tiêu chuẩn" if str(value).upper() == "DEFAULT" else str(value)


def _cart():
    return st.session_state.setdefault("ordering_cart", {})


def _identity(restaurant_id):
    return {
        "2642": ("🍗", "Gà rán · Fast Food"),
        "1803": ("🧋", "Trà trái cây · Trà sữa"),
        "145": ("☕", "Cà phê · Đồ uống"),
    }.get(str(restaurant_id), ("🍽️", "Món ngon mỗi ngày"))


def _restaurant_cards(restaurants):
    st.title("Đặt món hôm nay")
    st.caption("3 nhà hàng đang hỗ trợ đặt món trực tiếp")
    search = st.text_input("Tìm nhà hàng", placeholder="Bạn muốn ăn gì hôm nay?")
    columns = st.columns(3)
    for i, restaurant in enumerate(restaurants):
        if search.casefold() not in restaurant["restaurant_name"].casefold():
            continue
        with columns[i % 3], st.container(border=True):
            has_image = _image(restaurant["restaurant_id"])
            icon, category = _identity(restaurant["restaurant_id"])
            st.markdown(
                ('' if has_image else f'<div class="food-art">{icon}</div>') + '<span class="live-pill">LIVE</span>',
                unsafe_allow_html=True,
            )
            st.subheader(restaurant["restaurant_name"])
            st.caption(category)
            menu_count = len(
                api_call("GET", f"/ordering/restaurants/{restaurant['restaurant_id']}/menu")
            )
            st.caption(f"{menu_count} món trong thực đơn")
            if st.button(
                "Xem thực đơn →",
                key="choose_" + restaurant["restaurant_id"],
                use_container_width=True,
            ):
                # Preserve the previous cart until an explicit restaurant change.
                if (
                    _cart()
                    and st.session_state.get("ordering_cart_restaurant")
                    != restaurant["restaurant_id"]
                ):
                    st.warning(
                        "Giỏ hàng thuộc nhà hàng khác. Hãy hoàn tất hoặc xóa giỏ hàng trước."
                    )
                    return
                st.session_state["ordering_restaurant"] = restaurant["restaurant_id"]
                st.query_params["restaurant"] = restaurant["restaurant_id"]
                st.session_state.pop("ordering_order_id", None)
                st.session_state.pop("ordering_review_result", None)
                st.rerun()


def _menu(restaurant_id, restaurant_name):
    if st.button("← Nhà hàng"):
        st.session_state.pop("ordering_restaurant", None)
        st.query_params.pop("restaurant", None)
        st.query_params.pop("order", None)
        st.rerun()
    icon, category = _identity(restaurant_id)
    st.title(restaurant_name)
    st.caption(category + " · LIVE ORDERING")
    items = api_call("GET", f"/ordering/restaurants/{restaurant_id}/menu")
    search = st.text_input("Tìm món", placeholder="Tìm món yêu thích…")
    categories = list(dict.fromkeys(item["category"] for item in items))
    for category in categories:
        matching = [
            item
            for item in items
            if item["category"] == category and search.casefold() in item["item_name"].casefold()
        ]
        if not matching:
            continue
        st.subheader(category)
        columns = st.columns(2)
        for i, item in enumerate(matching):
            with columns[i % 2], st.container(border=True):
                if not _image(restaurant_id, item["item_name"]):
                    st.markdown(f'<div class="food-art small">{icon}</div>', unsafe_allow_html=True)
                st.markdown(f"**{item['item_name']}**")
                variants = [v for v in item["variants"] if v["variant_available"]]
                if not item["is_available"] or not variants:
                    st.caption("Tạm hết món")
                    continue
                variant = st.selectbox(
                    "Chọn phần",
                    variants,
                    format_func=lambda v: _variant_label(v["variant_name"])
                    + " · "
                    + money(v["unit_price"]),
                    key="variant_" + item["menu_item_id"],
                )
                if st.button(
                    "+ Thêm",
                    key="add_" + variant["variant_id"],
                    use_container_width=True,
                    disabled=bool(st.session_state.get("ordering_pending")),
                ):
                    cart = _cart()
                    st.session_state["ordering_cart_restaurant"] = restaurant_id
                    key = variant["variant_id"]
                    if key in cart:
                        cart[key]["quantity"] = min(99, cart[key]["quantity"] + 1)
                    else:
                        cart[key] = {
                            "variant_id": key,
                            "item_name": item["item_name"],
                            "variant_name": variant["variant_name"],
                            "unit_price": variant["unit_price"],
                            "quantity": 1,
                        }
                    st.rerun()


def _cart_view(restaurant_id):
    st.subheader("Giỏ hàng của bạn")
    cart = _cart()
    if not cart:
        st.caption("Chọn món ngon để bắt đầu nhé.")
        return
    if st.session_state.get("ordering_pending"):
        if error := st.session_state.get("ordering_submit_error"):
            st.error(error)
        st.warning(
            "Yêu cầu đang chờ xác nhận. Thử lại sẽ dùng cùng khóa chống trùng; không tạo đơn mới."
        )
        if st.button("Kiểm tra / gửi lại đơn đang chờ", key="retry_order"):
            _finish_pending()
        return
    total = Decimal(0)
    for key, line in list(cart.items()):
        price = Decimal(str(line["unit_price"]))
        subtotal = price * line["quantity"]
        total += subtotal
        st.write(
            f"{line['item_name']} · {_variant_label(line['variant_name'])} — "
            f"{line['quantity']} × {money(price)} = {money(subtotal)}"
        )
        minus, plus, remove = st.columns(3)
        if minus.button("−", key="minus_" + key, disabled=line["quantity"] <= 1):
            line["quantity"] -= 1
            st.rerun()
        if plus.button("+", key="plus_" + key, disabled=line["quantity"] >= 99):
            line["quantity"] += 1
            st.rerun()
        if remove.button("Xóa", key="remove_" + key):
            del cart[key]
            st.rerun()
    st.divider()
    st.metric("Tổng cộng", money(total))
    st.markdown(
        f'<a class="mobile-cart" href="#checkout">Giỏ hàng · {sum(line["quantity"] for line in cart.values())} món · {money(total)}</a>',
        unsafe_allow_html=True,
    )
    st.markdown('<div id="checkout"></div>', unsafe_allow_html=True)
    st.subheader("Thông tin giao hàng")
    with st.form("checkout"):
        name = st.text_input("Họ và tên")
        phone = st.text_input("Số điện thoại")
        address = st.text_area("Địa chỉ giao hàng", height=80)
        st.caption(
            "Thanh toán khi nhận hàng · Đơn thử nghiệm, không thu tiền. Thông tin giao hàng chỉ dùng trên màn hình này."
        )
        submit = st.form_submit_button("Đặt đơn", type="primary", use_container_width=True)
    if submit:
        if error := _validate_customer(name, phone, address):
            st.warning(error)
            return
        payload = {
            "restaurant_id": restaurant_id,
            "lines": [
                {"variant_id": line["variant_id"], "quantity": line["quantity"]}
                for line in cart.values()
            ],
        }
        fingerprint = hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()
        key = st.query_params.get("checkout_key") or uuid4().hex
        st.query_params["checkout_key"] = key
        st.session_state["ordering_pending"] = {
            "key": key,
            "payload": payload,
            "fingerprint": fingerprint,
        }
        _finish_pending()


def _track_order(order_id):
    order = api_call("GET", f"/ordering/orders/{order_id}")
    st.subheader("Theo dõi đơn hàng")
    st.success(f"Đơn hàng đã được lưu · Mã đơn: {order_id} · Trạng thái: {order['status']}")
    st.caption(f"Đơn #{order_id} · {money(order['total_amount'])}")
    st.caption("Thời gian Việt Nam: " + local_time(order.get("created_at")))
    st.button("Làm mới trạng thái", key="refresh_tracking")
    stages = [
        ("PENDING", "Đã đặt đơn"),
        ("PREPARING", "Đang chuẩn bị"),
        ("DELIVERING", "Đang giao"),
        ("DELIVERED", "Đã giao"),
    ]
    if order["status"] == "CANCELLED":
        st.warning("Đơn hàng đã huỷ")
    else:
        current = [k for k, _ in stages].index(order["status"])
        for i, (_, label) in enumerate(stages):
            st.write(("✓ " if i < current else "● " if i == current else "○ ") + label)
    reviewed = st.session_state.get("ordering_review_result")
    if order["status"] == "DELIVERED" and not (reviewed and reviewed.get("order_id") == order_id):
        st.success("✓ Giao hàng thành công · Bạn thấy món ăn thế nào?")
        with st.form("order_review"):
            rating = st.select_slider("Rating", options=[1, 2, 3, 4, 5], value=5)
            comment = st.text_area("Your review", height=130)
            submitted = st.form_submit_button("Submit review")
        if submitted:
            if not comment.strip():
                st.warning("Please enter your review before submitting.")
            else:
                result = api_call(
                    "POST",
                    f"/ordering/orders/{order_id}/review",
                    payload={"rating": rating, "comment": comment},
                )
                st.session_state["ordering_review_result"] = result
                st.rerun()
    if reviewed and reviewed.get("order_id") == order_id:
        result = reviewed
        st.markdown("#### AI Review Analysis")
        if result["overall_sentiment"] == "NOT_RELEVANT":
            st.info("NOT RELEVANT — This review is not related to restaurant or dining experience.")
            st.caption("PhoBERT ABSA skipped because the review was classified as not relevant.")
            return
        st.metric("Overall", result["overall_sentiment"].title())
        if result["reason"]:
            st.caption(result["reason"])
        for aspect in result["aspects"]:
            label = (
                aspect["label"]
                .replace("#GENERAL", "")
                .replace("#", " ")
                .replace("&", " & ")
                .title()
            )
            st.markdown(
                f'<div class="aspect-result"><strong>{escape(label)}</strong><span>{escape(aspect["sentiment"].title())}</span></div>',
                unsafe_allow_html=True,
            )


def _order_control():
    st.title("Order Control · Quản lý đơn")
    st.caption(
        "Chỉ dành cho người vận hành được cấp quyền. Thao tác qua API canonical và transactional outbox."
    )
    token = st.session_state.get("ordering_operator_token")
    if not token:
        with st.form("operator_login"):
            secret = st.text_input("Mã truy cập người vận hành", type="password")
            login = st.form_submit_button("Đăng nhập Order Control")
        if login:
            api_call("GET", "/ordering/operator", headers={"Authorization": "Bearer " + secret})
            st.session_state["ordering_operator_token"] = secret
            st.rerun()
        return
    if st.button("Đăng xuất Order Control"):
        st.session_state.pop("ordering_operator_token", None)
        st.rerun()
    headers = {"Authorization": "Bearer " + token}
    api_call("GET", "/ordering/operator", headers=headers)
    status = st.selectbox(
        "Lọc trạng thái", ["Tất cả", "PENDING", "PREPARING", "DELIVERING", "DELIVERED", "CANCELLED"]
    )
    st.button("Làm mới danh sách")
    if message := st.session_state.pop("ordering_control_feedback", None):
        st.success(message)
    orders = api_call("GET", "/ordering/orders", headers=headers)
    matching = [o for o in orders if status == "Tất cả" or o["status"] == status]
    st.caption("Tối đa 50 đơn gần nhất. " + str(len(matching)) + " đơn phù hợp.")
    if not matching:
        st.info("Không có đơn phù hợp.")
    for order in matching:
        oid = order["order_id"]
        with st.expander(f"{oid} · {order['status']} · {money(order['total_amount'])}"):
            st.write(order.get("restaurant_name", order["restaurant_id"]))
            st.caption("Thời gian Việt Nam: " + local_time(order.get("created_at")))
            if st.button("Xem chi tiết đơn", key="detail_" + oid):
                st.session_state["ordering_control_selected"] = oid
            # Expander bodies execute even when collapsed. Fetch only the chosen
            # order rather than performing up to 50 serial API/DB reads per rerun.
            detail = (
                api_call("GET", "/ordering/orders/" + oid)
                if st.session_state.get("ordering_control_selected") == oid
                else order
            )
            st.write("Trạng thái hiện tại: " + detail["status"])
            for line in detail.get("items", []):
                st.write(
                    f"{line['item_name']} · {line['variant_name']} × {line['quantity']} · {money(line['subtotal'])}"
                )
            next_label = {
                "PENDING": "Nhận đơn / chuẩn bị",
                "PREPARING": "Bắt đầu giao",
                "DELIVERING": "Đã giao thành công",
            }
            if detail["status"] in next_label:
                advance, cancel = st.columns(2)
                action = None
                if advance.button(next_label[detail["status"]], key="advance_" + oid):
                    action = "advance"
                if cancel.button("Hủy đơn", key="cancel_" + oid):
                    action = "cancel"
                if action:
                    result = api_call(
                        "POST",
                        f"/ordering/orders/{oid}/{action}?expected_status={detail['status']}",
                        headers=headers,
                    )
                    st.session_state["ordering_control_feedback"] = (
                        f"{oid}: {result['previous_status']} → {result['status']}"
                    )
                    st.rerun()


def main():
    st.set_page_config(page_title="Foody Live · Đặt món", page_icon="🍽️", layout="wide")
    apply_ordering_styles()
    dark = st.toggle("Giao diện tối", value=False)
    st.markdown(CSS, unsafe_allow_html=True)
    if dark:
        st.markdown(DARK_CSS, unsafe_allow_html=True)
    from src.portable.banner import show

    show()
    count = sum(line["quantity"] for line in _cart().values())
    st.markdown(
        f'<div class="brand-bar"><strong>Foody Live<span> / món ngon, mỗi ngày</span></strong><span>Giỏ hàng · {count}</span></div>',
        unsafe_allow_html=True,
    )
    try:
        page = st.radio("Điều hướng", ["Đặt món", "Order Control"], horizontal=True)
        if page == "Order Control":
            _order_control()
            return
        restaurants = api_call("GET", "/ordering/restaurants")
        by_id = {item["restaurant_id"]: item["restaurant_name"] for item in restaurants}
        if (
            "ordering_restaurant" not in st.session_state
            and st.query_params.get("restaurant") in by_id
        ):
            st.session_state["ordering_restaurant"] = st.query_params["restaurant"]
        if not st.session_state.get("ordering_order_id") and st.query_params.get("order"):
            st.session_state["ordering_order_id"] = st.query_params["order"]
        restaurant_id = st.session_state.get("ordering_restaurant")
        if restaurant_id is None:
            _restaurant_cards(restaurants)
        elif restaurant_id in by_id:
            if order_id := st.session_state.get("ordering_order_id"):
                _track_order(order_id)
                if st.button("Đặt thêm món"):
                    st.session_state.pop("ordering_order_id", None)
                    st.query_params.pop("order", None)
                    st.rerun()
            else:
                menu, cart = st.columns((2.2, 1), gap="large")
                with menu:
                    _menu(restaurant_id, by_id[restaurant_id])
                with cart, st.container(border=True, key="cart_panel"):
                    _cart_view(restaurant_id)
        else:
            st.session_state.pop("ordering_restaurant", None)
            st.rerun()
    except ValueError as error:
        st.error(str(error))


if __name__ == "__main__":
    main()
