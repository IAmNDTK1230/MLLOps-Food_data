"""Customer capability + PostgreSQL row-lock cancellation; no cloud/model calls."""

import hmac

from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, Field, field_validator

from src.ordering.demo_progression import DATASET
from src.ordering.public_reviews import tracking_secret
from src.ordering.service import change_status, get_order
from src.security.public_ordering import enabled

ELIGIBLE = {"PENDING", "PREPARING"}


class Cancellation(BaseModel):
    model_config = ConfigDict(extra="forbid")
    expected_status: str = Field(min_length=1, max_length=20)
    reason: str | None = Field(default=None, max_length=300)

    @field_validator("reason")
    @classmethod
    def clean_reason(cls, value):
        if value and any(ord(c) < 32 for c in value):
            raise ValueError("Lý do không được có ký tự điều khiển")
        return value.strip() or None if value is not None else None


def reason_supported(conn):
    return bool(
        conn.execute(
            "SELECT 1 FROM information_schema.columns WHERE table_schema=current_schema() AND table_name='order_status_history' AND column_name='cancellation_reason'"
        ).fetchone()
    )


def cancel(conn, order_id, supplied, body):
    if not enabled() or not supplied or len(order_id) > 160:
        raise HTTPException(403, "Phiên này không có quyền hủy đơn.")
    if not hmac.compare_digest(supplied.encode(), tracking_secret(order_id).encode()):
        raise HTTPException(403, "Phiên này không có quyền hủy đơn.")
    row = conn.execute(
        "SELECT order_status,source,source_dataset FROM fact_order WHERE order_id=%s FOR UPDATE",
        (order_id,),
    ).fetchone()
    if not row or row[1] != "live_web" or row[2] != DATASET:
        raise HTTPException(403, "Đơn hàng không thuộc phiên đặt món public được hỗ trợ.")
    if row[0] == "CANCELLED":
        saved = False
        if reason_supported(conn):
            saved = bool(
                conn.execute(
                    "SELECT 1 FROM order_status_history WHERE order_id=%s AND new_status='CANCELLED' AND cancellation_reason IS NOT NULL LIMIT 1",
                    (order_id,),
                ).fetchone()
            )
        return {**get_order(conn, order_id), "idempotent_replay": True, "reason_persisted": saved}
    if row[0] not in ELIGIBLE:
        raise HTTPException(409, "Đơn đã bắt đầu giao hoặc đã hoàn tất; không thể tự hủy.")
    if body.expected_status != row[0]:
        raise HTTPException(409, "Trạng thái đơn vừa thay đổi; hãy làm mới trước khi hủy.")
    if body.reason and not reason_supported(conn):
        raise HTTPException(
            409, "Schema hiện chưa lưu lý do hủy; bỏ trống lý do hoặc liên hệ người vận hành."
        )
    change_status(conn, order_id, cancel=True, expected_status=row[0])
    if body.reason:
        conn.execute(
            "UPDATE order_status_history SET cancellation_reason=%s WHERE status_event_id=(SELECT MAX(status_event_id) FROM order_status_history WHERE order_id=%s AND new_status='CANCELLED')",
            (body.reason, order_id),
        )
    # The existing fact_order trigger emits ORDER_CANCELLED in this same transaction.
    return {
        **get_order(conn, order_id),
        "idempotent_replay": False,
        "reason_persisted": bool(body.reason),
    }
