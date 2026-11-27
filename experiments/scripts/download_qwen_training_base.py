"""Pinned official HF training weights; GGUF is never treated as a training checkpoint."""

import json
import os
from pathlib import Path

from experiments.scripts.common import ROOT, sha, write


def main():
    cache = ROOT / "experiments/runtime/hf"
    cache.mkdir(parents=True, exist_ok=True)
    os.environ.update(HF_HOME=str(cache), HF_HUB_DISABLE_XET="1", HF_HUB_DISABLE_PROGRESS_BARS="1")
    from huggingface_hub import HfApi, snapshot_download

    records = []
    for repo in ["Qwen/Qwen2.5-3B-Instruct", "Qwen/Qwen2.5-3B"]:
        info = HfApi().model_info(repo, revision="main", files_metadata=True, token=False)
        expected = [
            {"file": f.rfilename, "bytes": f.size, "sha256": f.lfs.sha256 if f.lfs else None}
            for f in info.siblings
            if f.rfilename.endswith(".safetensors")
        ]
        record = {
            "model": repo,
            "revision": info.sha,
            "license": str(info.card_data.license),
            "expected_weight_files": expected,
            "training_source": "Official safetensors, NOT production GGUF",
            "cache_scope": "versioned experiment runtime only",
        }
        records.append(record)
        write(ROOT / "experiments/manifests/qwen_upstream_sources.json", records)
        path = Path(
            snapshot_download(
                repo,
                revision=info.sha,
                cache_dir=str(cache / "hub"),
                token=False,
                max_workers=1,
                allow_patterns=[
                    "*.safetensors",
                    "*.safetensors.index.json",
                    "config.json",
                    "tokenizer.json",
                    "tokenizer_config.json",
                    "vocab.json",
                    "merges.txt",
                    "generation_config.json",
                    "special_tokens_map.json",
                    "LICENSE",
                    "README.md",
                ],
            )
        )
        for file in expected:
            artifact = path / file["file"]
            assert artifact.stat().st_size == file["bytes"] and (
                not file["sha256"] or sha(artifact) == file["sha256"]
            )
        record.update(
            snapshot=str(path.relative_to(ROOT)),
            download_status="COMPLETED",
            weight_hashes_verified=True,
        )
        write(ROOT / "experiments/manifests/qwen_upstream_sources.json", records)
        print(
            json.dumps(
                {
                    "model": repo,
                    "revision": info.sha,
                    "download_status": "COMPLETED",
                    "bytes": sum(f["bytes"] for f in expected),
                }
            ),
            flush=True,
        )


if __name__ == "__main__":
    try:
        main()
    except Exception as error:
        write(
            ROOT / "experiments/manifests/qwen_download_failure.json",
            {
                "status": "FAILED",
                "error_type": type(error).__name__,
                "message": "Public checkpoint download/verification failed; private or signed request details suppressed",
            },
        )
        raise RuntimeError(
            "Public Qwen checkpoint download failed; see sanitized failure manifest"
        ) from None
