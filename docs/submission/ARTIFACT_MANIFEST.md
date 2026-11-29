# Submission artifacts

Planned local output directory: `dist/submission_20261129/` (outside Git).

- FOODY_SOURCE_20261129.zip: reviewed committed source, tests, docs, templates, Docker/Compose/CI definitions; excludes .git, real env, weights, data, DB/indexes, caches/logs and old ZIPs.
- FOODY_EVIDENCE_20261129.zip: safe review3/submission reports, synthetic Qwen evidence, sanitized presentation figures and known limitations. Excludes warehouse record exports and private runtime artifacts.
- MODEL_MANIFEST_20261129.json: exact current model file paths, versions, sizes and SHA256; no model copies.
- DATASET_MANIFEST_20261129.json: provenance/schema/size/hash metadata only; customer rows/dump contents excluded.
- SHA256SUMS.txt: hashes of each archive and external manifest.
- SUBMISSION_INDEX.md: verified Git remote/branch/commit and actual archive paths/hashes/upload status, generated after packaging.

The accepted `dist/Foody_Intelligence_Portable_Demo.zip` is preserved unchanged, not copied into submission. Its existing SHA file remains alongside it. This is a separate internal runtime artifact, not implicitly authorized for public upload.

No Google Drive link is invented. Model source references are in MODEL_MANIFEST.json; private model/data delivery requires owner-controlled access. New source fixes/evidence remain available even though full cloud recovery is blocked.
