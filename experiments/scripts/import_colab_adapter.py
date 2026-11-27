"""Verify and import an explicitly supplied private adapter; no production deployment."""

import argparse
import json
import tarfile
from pathlib import Path

from safetensors import safe_open

from experiments.scripts.common import (  # Compatibility export; preserve the original module namespace.
    ROOT,
    sha,
    write,
)
from experiments.scripts.common import identity as identity


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("archive", type=Path)
    parser.add_argument("--evaluate", action="store_true")
    args = parser.parse_args()
    digest = sha(args.archive)
    destination = ROOT / "experiments/checkpoints/colab_import" / digest[:16]
    allowed = {
        "best/adapter_model.safetensors",
        "best/adapter_config.json",
        "adapter_manifest.json",
    }
    payload = {}
    with tarfile.open(args.archive, "r:gz") as tf:
        for member in tf.getmembers():
            assert member.isfile() and member.name in allowed and member.name not in payload, (
                "Unexpected, duplicate or linked member"
            )
            assert member.size < 500 * 1024**2, "Adapter member exceeds size limit"
            payload[member.name] = tf.extractfile(member).read()
    assert set(payload) == allowed
    manifest = json.loads(payload["adapter_manifest.json"])
    config = json.loads(payload["best/adapter_config.json"])
    result = manifest["results"]
    expected = json.loads(
        (ROOT / "experiments/datasets/manifests/sql_weak_v2.json").read_text(encoding="utf-8")
    )
    assert manifest["revision"] == "aa8e72537993ba99e69dfaafa59ed015b17504d1"
    assert (
        config["base_model_name_or_path"] == "Qwen/Qwen2.5-3B-Instruct"
        and config["revision"] == manifest["revision"]
    )
    assert (
        manifest["dataset_protocol"]["splits"] == expected["splits"]
        and manifest["dataset_protocol"]["source_csv_sha256"] == expected["source_csv_sha256"]
    )
    import hashlib

    assert (
        hashlib.sha256(payload["best/adapter_model.safetensors"]).hexdigest()
        == result["adapter_sha256"]
    )
    for name, body in payload.items():
        target = destination / name
        target.parent.mkdir(parents=True, exist_ok=True)
        if target.exists():
            assert target.read_bytes() == body, "Immutable import conflict"
        else:
            target.write_bytes(body)
    with safe_open(
        destination / "best/adapter_model.safetensors", framework="pt", device="cpu"
    ) as tensors:
        keys = list(tensors.keys())
        assert keys and all("lora_" in k for k in keys), "Only LoRA tensors allowed"
    write(
        destination / "import_receipt.json",
        {
            "archive_sha256": digest,
            "adapter_sha256": result["adapter_sha256"],
            "base_revision": manifest["revision"],
            "dataset_splits_verified": True,
            "production_deployed": False,
        },
        immutable=True,
    )
    if args.evaluate:
        from peft import PeftModel
        from transformers import AutoTokenizer

        from experiments.scripts.qwen_followup import load_model
        from experiments.scripts.qwen_weak_campaign import cases, evaluate

        sources = json.loads(
            (ROOT / "experiments/manifests/qwen_upstream_sources.json").read_text(encoding="utf-8")
        )
        source = next(s for s in sources if s["model"].endswith("Instruct"))
        tok = AutoTokenizer.from_pretrained(ROOT / source["snapshot"], local_files_only=True)
        tok.pad_token = tok.eos_token
        model = PeftModel.from_pretrained(
            load_model(source), destination / "best", is_trainable=False
        )
        measured = evaluate(
            model,
            tok,
            cases("test", "sql_weak_v2"),
            "colab_import_weak_sql_" + digest[:16],
            manifest["dataset_protocol"],
            manifest["revision"],
            adapter=result["adapter_sha256"],
        )
        write(destination / "local_evaluation.json", measured, immutable=True)
    print(
        json.dumps(
            {
                "adapter_imported_to": str(destination.relative_to(ROOT)),
                "evaluation_executed": args.evaluate,
                "production_deployed": False,
            }
        )
    )


if __name__ == "__main__":
    main()
