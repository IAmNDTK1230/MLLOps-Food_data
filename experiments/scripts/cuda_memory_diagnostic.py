"""Small synthetic-layer memory probe. No model/data/checkpoint load."""

import gc
import json
import os

os.environ["CUDA_MODULE_LOADING"] = "LAZY"
import torch

from experiments.scripts.common import ROOT, write


def main():
    stages = []

    def sample(label):
        free, total = torch.cuda.mem_get_info()
        r = {
            "stage": label,
            "free_bytes": free,
            "total_bytes": total,
            "torch_allocated_bytes": torch.cuda.memory_allocated(),
            "torch_reserved_bytes": torch.cuda.memory_reserved(),
        }
        stages.append(r)
        print(json.dumps(r), flush=True)

    torch.set_num_threads(2)
    sample("CUDA context only")
    import bitsandbytes as bnb

    sample("bitsandbytes imported")
    layer = bnb.nn.Linear4bit(
        2048,
        11008,
        bias=False,
        compute_dtype=torch.float16,
        quant_type="nf4",
        compress_statistics=True,
    ).to("cuda")
    sample("single synthetic4bit layer loaded")
    with torch.inference_mode():
        x = torch.zeros((1, 32, 2048), device="cuda", dtype=torch.float16)
        y = layer(x)
        torch.cuda.synchronize()
    sample("single synthetic prefill completed")
    del x, y, layer
    gc.collect()
    torch.cuda.empty_cache()
    sample("synthetic tensors and cache released")
    with torch.inference_mode():
        q = torch.zeros((1, 16, 256, 128), device="cuda", dtype=torch.float16)
        k = torch.zeros((1, 2, 256, 128), device="cuda", dtype=torch.float16)
        v = torch.zeros_like(k)
        y = torch.nn.functional.scaled_dot_product_attention(
            q, k, v, is_causal=True, enable_gqa=True
        )
        torch.cuda.synchronize()
    sample("synthetic Qwen-shaped SDPA completed")
    del q, k, v, y
    gc.collect()
    torch.cuda.empty_cache()
    sample("SDPA tensors and cache released")
    write(
        ROOT / "experiments/manifests/cuda_small_layer_diagnostic.json",
        {
            "CUDA_MODULE_LOADING": os.environ["CUDA_MODULE_LOADING"],
            "torch_runtime": torch.__version__,
            "full_models_loaded": 0,
            "stages": stages,
        },
    )


if __name__ == "__main__":
    main()
