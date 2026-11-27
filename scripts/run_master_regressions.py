"""Focused regression entry point. Explicitly excludes canonical write/import tests."""

import os

import pytest

FILES = [
    "tests/test_text_to_sql.py",
    "tests/test_text_to_sql_semantics.py",
    "tests/test_sales_semantic_plan.py",
    "tests/test_canonical_cross_chat.py",
    "tests/test_cross_semantic_contract.py",
    "tests/test_cross_plain_text.py",
    "tests/test_master_cross_routes.py",
    "tests/test_cloud_incremental_safety.py",
    "tests/test_master_sales_compatibility.py",
    "tests/test_cross_intelligence.py",
    "tests/test_sales_response.py",
    "tests/test_ui_sales.py",
    "tests/test_sales_streamlit_smoke.py",
    "tests/test_online_migration.py",
    "tests/test_live_ordering.py",
]


def main():
    if os.getenv("FOODY_DATABASE_URL"):
        os.environ.setdefault("FOODY_TEST_DATABASE_URL", os.environ["FOODY_DATABASE_URL"])
    return pytest.main(
        FILES
        + [
            "-k",
            "not sales_review_import and not live_lifecycle_postgres_rollback and not transactional_event_capture_and_publish_rollback",
            "-q",
        ]
    )


if __name__ == "__main__":
    raise SystemExit(main())
