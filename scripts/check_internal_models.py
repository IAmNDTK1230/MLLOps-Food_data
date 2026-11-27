"""Bounded offline production-adapter smoke; no training, DB, RAG writes or embedding load."""

import hashlib
import json
import resource
import time
from pathlib import Path


def main():
    manifest = json.loads(Path("config/portable/model_manifest.json").read_text())
    verified = []
    for row in manifest["files"]:
        file = Path(row["path"])
        h = hashlib.sha256()
        with file.open("rb") as stream:
            for block in iter(lambda: stream.read(8 * 1024 * 1024), b""):
                h.update(block)
        assert file.stat().st_size == row["bytes"] and h.hexdigest() == row["sha256"]
        verified.append(row["path"])
    gguf = next(Path(r["path"]) for r in manifest["files"] if r["path"].endswith(".gguf"))
    with gguf.open("rb") as stream:
        header = stream.read(8)
    assert header[:4] == b"GGUF" and int.from_bytes(header[4:], "little") == 3
    from src.foody.review_models.relevance import domain_relevance, proxy_resources

    text = "đồ ăn ngon"
    assert domain_relevance(text)["relevance_label"] == "RELEVANT"
    proxy, config, proxy_sha = proxy_resources()
    probabilities = proxy.predict_proba([text])[0]
    assert (
        list(proxy.classes_) == [0, 1]
        and len(probabilities) == 2
        and abs(sum(probabilities) - 1) < 1e-6
    )
    from src.foody.review_models.phobert_absa_adapter import PhoBERTABSAAdapter

    started = time.monotonic()
    result = PhoBERTABSAAdapter().predict(text)
    assert result["relevance_label"] == "RELEVANT"
    native = result["raw_output"]["native_aspect_predictions"]
    assert len(native) == 12
    assert all(len(r["label_scores"]) == 4 for r in native)
    report = {
        "status": "PASS",
        "manifest_files_verified": len(verified),
        "relevance_deserialized_and_predict_proba": "PASS",
        "relevance_sha256": proxy_sha,
        "production_phobert_adapter_load_and_forward": "PASS",
        "native_aspect_heads": len(native),
        "classes_per_head": 4,
        "accepted_model_version": result["metadata"]["version"],
        "forward_and_load_seconds": round(time.monotonic() - started, 3),
        "peak_rss_kib": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
        "training_performed": False,
        "embedding_model_loaded": False,
        "qwen_header_and_hash": "PASS",
        "second_qwen_server_started": False,
        "full_qwen_rag_suite": "SKIPPED",
        "scope": "One synthetic dining input, actual production CPU adapter; not benchmark accuracy or full-stack/clean-machine acceptance",
    }
    Path("/release-output/model_load_checks.json").write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report))


if __name__ == "__main__":
    main()
