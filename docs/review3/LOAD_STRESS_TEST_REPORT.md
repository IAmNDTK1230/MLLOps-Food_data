# Load/stress report

Measured load acceptance BLOCKED. k6 not installed; no separate production-like RAG target/model resource budget verified. No RPS,P50,P99,peakcapacity/failure rate generated. Serial BM25 timing is not concurrent load.

scripts/review3/load.js prepared: api2VU10sGET/health,rag1VU10s with30s timeout. Explicit FOODY_TEST_ISOLATED=true; local-only target defaults18000 instead of accepted8000. RAG additionally FOODY_ALLOW_MODEL_LOAD=true and selected fixture restaurant. No order/review/cloud routes. Retrieval mode fails explicitly: no retrieval-only endpoint; use read-only BM25 benchmark, not mislabel generation as retrieval.

After installing official k6 and owner-approved isolated target:
```powershell
$env:FOODY_TEST_ISOLATED='true'
$env:FOODY_TEST_BASE='http://127.0.0.1:18000'
$env:FOODY_TEST_MODE='api'
k6 run scripts/review3/load.js
```
Do not run if port18000 is not isolated. Expected health200; model-free API readiness503 is not a false pass. Proposed SLA API P95<1000ms/failure<1%,RAG P95<30000ms; thresholds are not measurements. Capture actual summary, CPU/RSS/VRAM with dedicated sampler; declare warmup, staged bounded concurrency/repeats to find capacity. One low stage cannot establish maximum load. Stop on memory pressure, production linkage or cloud traffic.
