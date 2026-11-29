# RAG guardrails report

Existing src/rag_v3 preserves dense/MiniLM+BM25/hybrid, scoped retrieval, bounded evidence, strict generated schema/citation support checks, contradictory evidence handling, insufficient-evidence/extractive fallback. Source review IDs/restaurant metadata are real; do not invent page numbers.

Changes: RetrievalRequest rejects blank/over2000query and obvious instruction-control patterns; NFKC screening excludes untrusted source instructions before generation packet, fallback and citations.6source-injection fixtures prove unsafe ID excluded while clean evidence retained. Existing RAG fixtures verify unsupported/unknown refs, contradictions, malformed output, off-topic claims and fallback.

RAG_SECURITY_TEST_RESULTS.json enumerates exact executed JUnit test IDs (some are feature, not security tests). Fixture evidence is not a live model red-team certification. Regex can miss encoded/novel attacks and can reject innocent quotations. No comprehensive toxicity/OOD classifier added. Citation presence is not proof of correctness independent of evidence support.

Direct Qwen SSE is separately operator-authorized and marked ungrounded. Normal RAG remains buffered pending validation; streaming RAG acceptance PARTIAL. No secret/tool access or client-selected URL/system prompt allowed. Existing history buffer bounded; persisted history cannot bypass validation.

BM25 current tiny known-positive eval5/6; no claimed hybrid improvement. No live jailbreak sweep, full OOD benchmark, new embeddings or index writes. Next: independent attack corpus with benign controls and actual model trials on an isolated authorized target.
