"""Explicit model-free CI test selection; no collection of integration/research suites."""

TESTS = [
    "tests/test_config.py",
    "tests/test_normalizer.py",
    "tests/test_models.py",
    "tests/test_validator.py",
    "tests/test_manifest.py",
    "tests/test_cloud_incremental_safety.py",
    "tests/test_cloud_foundation.py",
    "tests/test_dbt_project.py",
    "tests/test_dbt_contracts.py",
    "tests/test_portable_release_controls.py",
    "tests/test_commit_safety.py",
    "tests/test_integration_commit_guard.py",
    "tests/test_monitoring_audit_contract.py",
    "tests/test_ci_sandbox.py",
    "tests/test_sales_planner.py",
    "tests/test_sales_planner_advanced.py",
    "tests/test_sales_semantic_plan.py",
    "tests/test_sales_metric_ontology.py",
    "tests/test_sales_response.py",
    "tests/test_text_to_sql.py",
    "tests/test_text_to_sql_semantics.py",
    "tests/test_cross_plain_text.py",
    "tests/test_cross_semantic_contract.py",
    "tests/test_portable_package.py",
    "tests/test_airflow_batch.py",
    "tests/test_observability.py",
    "tests/test_ordering_web_fix.py",
    "tests/test_public_ordering.py",
    "tests/test_demo_progression.py",
    "tests/test_public_reviews.py",
    "tests/test_public_review_sync.py",
    "tests/test_review_automation.py",
    "tests/test_sales_review_automation.py",
    "tests/test_final_system_regression.py",
    "tests/test_ordering_lamp_review.py",
    "tests/test_ordering_visual_polish.py",
    "tests/test_review_projection.py",
    "tests/test_review_relevance.py::test_exact_original_thresholds_and_uncertain_policy",
]

if __name__ == "__main__":
    import subprocess
    import sys

    raise SystemExit(
        subprocess.call(
            [
                sys.executable,
                "-m",
                "pytest",
                "-q",
                "-p",
                "scripts.ci.safety_plugin",
                *TESTS,
                "--junitxml=logs/git_precommit/pytest.xml",
            ]
        )
    )
