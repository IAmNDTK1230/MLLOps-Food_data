"""Read-only protected artifact hashes; no container/database/index APIs."""

import json

from experiments.scripts.common import CAMPAIGN, ROOT, sha, write

KNOWN = {
    "models/phobert_absa/absa.pt": "c4df8093f202deb83589b6884504f6cb9567ed6d6e62bd60a10845d46e2fef48",
    "models/phobert_absa/relevance.joblib": "924dff55776c160ecb6f13f155ea731cbe28069a5731aa93cfcc6648545f3a77",
    "models/qwen_v3/qwen2.5-3b-instruct-q4_k_m.gguf": "626b4a6678b86442240e33df819e00132d3ba7dddfe1cdc4fbb18e0a9615c62d",
    "models/embeddings/models--Qdrant--paraphrase-multilingual-MiniLM-L12-v2-onnx-Q/snapshots/faf4aa4225822f3bc6376869cb1164e8e3feedd0/model_optimized.onnx": "634d0f66c29dc934c8fa72b8a4fe91dd4d420a22f1d82a241058d4316e659a99",
    "dist/Foody_Intelligence_Portable_Demo.zip": "f0f203a5d5e5b27af8abdb73c18130b307fbad3d1d67c9d11d034205c3d30acd",
    "dist/Foody_Intelligence_Portable_Demo/data/foody/rag/reviews_2025_2026.jsonl": "63376aa9677e7fd904739ac784815debe27058f4f67eb2ceb91e186b72ae8353",
}


def main():
    rows = []
    for name, expected in KNOWN.items():
        p = ROOT / name
        actual = sha(p)
        rows.append(
            {
                "path": name,
                "bytes": p.stat().st_size,
                "sha256": actual,
                "expected_sha256": expected,
                "matches_prior_accepted_hash": actual == expected,
            }
        )
        assert actual == expected, "Protected artifact mismatch: " + name
    # No pre-campaign full index hash was captured; a current hash is not proof of byte identity.
    indexes = []
    for base in [
        ROOT / "data/foody/lexical_index_review_2025_2026",
        ROOT / "data/foody/vector_store_review_2025_2026",
    ]:
        for p in sorted(base.rglob("*")):
            if p.is_file():
                indexes.append(
                    {"path": str(p.relative_to(ROOT)), "bytes": p.stat().st_size, "sha256": sha(p)}
                )
    write(
        ROOT / "experiments/manifests/accepted_artifact_protection.json",
        {
            "campaign": CAMPAIGN,
            "verified_prior_hashes": rows,
            "index_current_hashes": indexes,
            "index_pre_campaign_hash_available": False,
            "index_protection_claim": "No production index writer/client was invoked; current hashes recorded. No invented pre-run byte-identity proof.",
            "live_database_claim": "No write/restore/enrichment/seed/import command invoked; live database count not verified while Docker engine unavailable.",
            "portable_zip_rebuilt": False,
        },
    )
    print(
        json.dumps(
            {
                "prior_hashes_verified": len(rows),
                "current_index_files_hashed": len(indexes),
                "portable_zip_unchanged": True,
            }
        )
    )


if __name__ == "__main__":
    main()
