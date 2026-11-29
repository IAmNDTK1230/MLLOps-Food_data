# Model optimization report

## Observed artifacts

- Qwen models/qwen_v3/qwen2.5-3b-instruct-q4_k_m.gguf:2,104,932,768bytes; llama.cpp, Compose ctx-size2048. Quantized model exists; no paired unquantized run.
- MiniLM ONNX snapshots/faf4aa4225822f3bc6376869cb1164e8e3feedd0/model_optimized.onnx:235,052,644bytes. No reload/re-embedding.
- absa.pt SHA256 c4df8093f202deb83589b6884504f6cb9567ed6d6e62bd60a10845d46e2fef48; relevance.joblib 924dff55776c160ecb6f13f155ea731cbe28069a5731aa93cfcc6648545f3a77: actual hashes match accepted policy.

## R3-BM25 actual measurement

AMD Ryzen7 6800H,8cores/16threads; Windows Python3.12 SQLite FTS, existing database read-only+query_only.6known-positive questions, same restaurant filters, top5;1warmup/question excluded,3timed repeats/question,n18. Mean63.803444ms,median61.637ms,nearest-rankP9581.6702ms. Known-positive Recall@5=5/6=0.833333; sparse judgments, unjudged hits are not negatives.

CSV: INFERENCE_BENCHMARK.csv. Reproduce: .venv-ci/Scripts/python.exe -B -m scripts.review3.benchmark_readonly (overwrites this outputCSV only; preserve prior measurement when comparing). Qrels reports/rag/review_2025_2026_known_relevance.json SHA256 e763e0c7850a613f7f22af065f8ea1894722247dfe64dbfa5d0c14388ffeac63. No indexing/telemetry/model inference.

## Limits / paired protocol

No before/after generation, TTFT,TPS,init,RAM/VRAM,F1 comparison executed. Docker recovered and Qwen health200, but health is not benchmark. No percentage speedup/memory saving defended. Prior v1 SQL INVALID and v2 0/24 results unchanged.

Need exact baseline artifact/runtime, identical hardware/context/inputlength/evalsplit/prompts, declared warmup, repeated samples, processRSS/peakVRAM and real token counts/TTFT; separate init from steady state. Report failures and quality, not only timing. Current6cases too small for general quality conclusions; dense/hybrid comparison not rerun.
