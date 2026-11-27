"""Tokenizer-only lengths and meta-device parameter counts; no checkpoint/full model load."""

import json

import torch

from experiments.scripts.audit_campaign import distribution
from experiments.scripts.common import ROOT, data, sha, write
from src.experiments.phobert.model import PhoBERTABSA, tokenizer


def main():
    rows, texts, clean, protocol = data()
    tok = tokenizer()
    lengths = {}
    for split, values in texts.items():
        sizes = [len(tok.encode(t, add_special_tokens=True, truncation=False)) for t in values]
        lengths[split] = {
            "tokens": distribution(sizes),
            "over_limit_128": sum(n > 128 for n in sizes),
            "over_limit_256": sum(n > 256 for n in sizes),
            "discarded_tokens_128": sum(max(0, n - 128) for n in sizes),
            "discarded_tokens_256": sum(max(0, n - 256) for n in sizes),
        }
    with torch.device("meta"):
        model = PhoBERTABSA(pretrained=False)
    parameters = sum(p.numel() for p in model.parameters())
    registered_trainable = sum(p.numel() for p in model.parameters() if p.requires_grad)
    unused_pooler = sum(p.numel() for p in model.encoder.pooler.parameters())
    result = {
        "protocol": protocol,
        "segmented_token_lengths": lengths,
        "architecture_registered_parameters": parameters,
        "registered_requires_grad_parameters": registered_trainable,
        "unused_pooler_registered_parameters": unused_pooler,
        "gradient_connected_parameter_estimate": registered_trainable - unused_pooler,
        "parameter_audit_method": "Same source architecture on meta device; no tensor weights allocated, checkpoint not loaded. CLS last_hidden_state used, pooler output unused.",
        "actual_torch_runtime": torch.__version__,
        "actual_torch_module": str(torch.__file__),
        "actual_cuda_runtime": torch.version.cuda,
        "tokenizer_vocab_sha256": sha(ROOT / "models/phobert_absa/tokenizer/vocab.txt"),
    }
    write(ROOT / "experiments/manifests/phobert_token_resource_audit.json", result, immutable=True)
    print(
        json.dumps(
            {
                "parameters": parameters,
                "unused_pooler": unused_pooler,
                "test_over_limit_128": lengths["test"]["over_limit_128"],
                "test_over_limit_256": lengths["test"]["over_limit_256"],
                "full_weights_loaded": False,
            }
        )
    )


if __name__ == "__main__":
    main()
