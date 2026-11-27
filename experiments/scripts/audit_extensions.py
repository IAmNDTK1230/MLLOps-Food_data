"""Read-only original corpus/tokenizer audit and evidence snapshot."""

import importlib.metadata
import json
import unicodedata

from tokenizers import Tokenizer

from experiments.scripts.audit_campaign import distribution
from experiments.scripts.common import CAMPAIGN, ROOT, data, sha, write


def main():
    emb = (
        ROOT
        / "models/embeddings/models--Qdrant--paraphrase-multilingual-MiniLM-L12-v2-onnx-Q/snapshots/faf4aa4225822f3bc6376869cb1164e8e3feedd0"
    )
    tok = Tokenizer.from_file(str(emb / "tokenizer.json"))
    tok.no_truncation()
    tok.no_padding()
    source = ROOT / "data/foody/rag/reviews_2025_2026.jsonl"
    lengths = []
    ids = set()
    restaurants = set()
    for line in source.open(encoding="utf-8"):
        item = json.loads(line)
        assert item["id"] not in ids
        ids.add(item["id"])
        restaurants.add(str(item["metadata"]["restaurant_id"]))
        lengths.append(len(tok.encode(item["text"]).ids))
    rows, texts, clean, protocol = data()

    def normal(s):
        return "".join(c for c in unicodedata.normalize("NFC", s).casefold() if c.isalnum())

    mismatches = {
        s: sum(normal(r["text"]) != normal(t) for r, t in zip(rows[s], texts[s], strict=False))
        for s in rows
    }
    # Segmentation may normalize punctuation/case; audit mismatches, never silently replace text.
    result = {
        "original_rag": {
            "rows": len(ids),
            "restaurants": len(restaurants),
            "sha256": sha(source),
            "tokens": distribution(lengths),
            "over_limit_128": sum(n > 128 for n in lengths),
            "discarded_tokens_128": sum(max(0, n - 128) for n in lengths),
            "source_scope": "Original accepted corpus, read only; not a release export",
        },
        "segmentation_alphanumeric_alignment_mismatches": mismatches,
        "protocol": protocol,
    }
    write(
        ROOT / "experiments/datasets/manifests/campaign_audit_extension.json",
        result,
        immutable=True,
    )
    code = {}
    for base in [ROOT / "experiments/scripts", ROOT / "scripts/wandb", ROOT / "src/experiments"]:
        for path in sorted(base.rglob("*.py")):
            code[str(path.relative_to(ROOT))] = sha(path)
    write(
        ROOT / "experiments/manifests/campaign_source_snapshot.json",
        {
            "campaign": CAMPAIGN,
            "git_commit": None,
            "source_control": "Extracted project has no Git directory; these are post-run file hashes, not proof of a pre-run commit",
            "files": code,
        },
    )
    packages = sorted(
        {
            f"{d.metadata['Name']}=={d.version}"
            for d in importlib.metadata.distributions()
            if d.metadata.get("Name")
        }
    )
    (ROOT / "experiments/manifests/research_environment_freeze.txt").write_text(
        "\n".join(packages) + "\n", encoding="utf-8"
    )
    print(
        json.dumps(
            {
                "original_rag_rows": len(ids),
                "truncated_docs": result["original_rag"]["over_limit_128"],
                "segmentation_alignment_mismatches": mismatches,
                "source_files_hashed": len(code),
            }
        )
    )


if __name__ == "__main__":
    main()
