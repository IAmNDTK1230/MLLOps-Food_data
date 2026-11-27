"""Frozen source and incrementally extended RAG artifact acceptance."""

import json
from pathlib import Path

import pytest

from src.demo import demo_config, demo_preflight
from src.foody.review_runtime import active_manifest, new_corpus_active


def test_active_demo_configuration_is_v3_3b():
    config = demo_config()
    assert config["rag_version"] == "RAG_V3"
    assert config["qwen_config"] == "qwen_v3_3b.yaml"
    assert config["qwen_provenance"] == "models/qwen_v3/provenance.json"
    assert config["top_k"] == 5


@pytest.mark.skipif(
    not all(
        Path(path).exists()
        for path in (
            "data/foody/source/foody_reviews.csv",
            "data/foody/vector_store/index_manifest.json",
            "data/foody/lexical_index/reviews.sqlite",
            "models/qwen_v3/qwen2.5-3b-instruct-q4_k_m.gguf",
            "state/llmops.sqlite",
        )
    ),
    reason="Requires private local demo artifacts; CI uses synthetic tests",
)
def test_frozen_demo_artifacts_pass_read_only_preflight():
    result = demo_preflight()
    assert result["status"] == "PASS", result["details"]
    if new_corpus_active():
        manifest = active_manifest()
        rag_count = json.loads(
            Path("data/foody/vector_store_review_2025_2026/index_manifest.json").read_text(
                encoding="utf-8"
            )
        )["document_count"]
        assert rag_count >= manifest["documents"]["document_count"]
        assert result["counts"] == {
            "foody_reviews": manifest["row_count"],
            "restaurants": manifest["restaurant_count"],
            "rag_docs": rag_count,
            "vector_count": rag_count,
        }
    else:
        assert result["counts"] == {
            "foody_reviews": 33946,
            "restaurants": 2110,
            "rag_docs": 32457,
            "vector_count": 32457,
        }


@pytest.mark.skipif(
    not all(
        Path(path).exists()
        for path in (
            "data/foody/processed/reviews_2025_2026_enriched.parquet",
            "models/qwen_v3/qwen2.5-3b-instruct-q4_k_m.gguf",
            "state/llmops.sqlite",
        )
    ),
    reason="Requires local packaged artifacts",
)
def test_docker_preflight_does_not_require_machine_specific_llama_path(monkeypatch):
    monkeypatch.setenv("FOODY_DEMO_RUNTIME", "docker")
    result = demo_preflight()
    assert result["checks"]["Qwen 3B"] == "PASS"
    assert result["details"]["Qwen 3B"]["runtime"] == "Docker Compose qwen service"
