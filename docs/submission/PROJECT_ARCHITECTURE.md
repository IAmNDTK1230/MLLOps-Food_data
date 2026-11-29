# Project architecture

```mermaid
flowchart LR
 C[Customer / Streamlit8502] --> A[FastAPI / authorization]
 A --> P[(PostgreSQL canonical)]
 P --> O[Transactional outbox]
 O --> F[Airflow scoped publisher — PAUSED]
 F --> S[Immutable S3 events]
 S --> R[Snowflake RAW + audit]
 R --> T[STAGING]
 T --> D[dbt scoped marts]
 D --> B[Intelligence Web8501]
 P --> B
 B --> AI[Sales / Cross / Review / RAG]
 AI --> M[PhoBERT / MiniLM / BM25-Chroma / Qwen]
 A --> PR[Prometheus]
 B --> PR
 PR --> G[Grafana]
```

Historical ML train/dev/test data are separate from live public-demo feedback. Outbox publication is not warehouse acceptance; audit presence is not proof of actual RAW/STAGING/mart parity. Stable event/order IDs and sequence guards protect replay. PENDING/PREPARING customer cancellation uses per-order capability and atomic conditional transition/outbox. Operator actions remain separately authorized.

AI answers are labelled by actual path. Dynamic Qwen SQL, compiler verification and fallback are distinct measurements. New general SQL is opt-in and not accepted for generalization. RAG indexes and model weights stay outside source control; no rebuilding during packaging.

CI is source/model-free validation. Release workflow remains manual-only with reviewed SHA and Environment approval. Current source integration is not an application deployment. See existing review3 architecture/evidence for detailed contracts.
