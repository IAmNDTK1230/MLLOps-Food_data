# Foody Intelligence — Figure Index — 2026-11-25

12 PNG/SVG pairs generated only from existing numeric artifacts. No inference or retraining. All figures are published in the single derived-report run. Browser rendering remains blocked by authentication; API bindings are populated.

[W&B report](https://forge.coreweave.com/wandb/tuankiet1302051-fpt-university/foody-intelligence-aip491/reports/Foody-Intelligence-%E2%80%94-AI-Experiments-%26-Model-Evaluation--VmlldzoxODM1OTk4NA==)

## 01_model_comparison — TF-IDF baselines versus PhoBERT

[PNG](reports/defense/figures/01_model_comparison.png) · [SVG](reports/defense/figures/01_model_comparison.svg)

Dataset: VLSP2018 Restaurant; split: fixed TEST; n: 500.
Metric: Seed means: exact12state match; flattened4state micro/macro; mentioned36pair micro-F1.
Source run IDs: `baseline-retraining_fdad689de1142a4e`, `baseline-retraining_1ef7ac93317d6809`, `baseline-retraining_d6a8fa0911ac4961`, `baseline-retraining_10a60ee8d68c5620`, `baseline-retraining_ba2a5bfcff265ea6`, `baseline-retraining_75ded5c47c1dea6d`, `phobert-final_7af872aa3ef23f3b`, `phobert-final_54448baeee413d29`.
Limitations: LR/SVM3seeds; PhoBERT2. Same500reviews; no cross-dataset claim.
PNG SHA256: `cdee55d9c40aaef0c3a62df9b7e321c4dfb302fbf91465a57841ea6ee4aa1d5c`; SVG SHA256: `b0dce7f36f8c230f7ec594705219714bd9b40d7635c9d5b716ee47a833e5d190`.

## 02_phobert_training — PhoBERT: genuine epoch curves

[PNG](reports/defense/figures/02_phobert_training.png) · [SVG](reports/defense/figures/02_phobert_training.svg)

Dataset: VLSP2018 Restaurant; split: TRAIN / clean DEV; n: 2961 /1252.
Metric: Logged epoch losses and DEV pair F1; no fabricated steps.
Source run IDs: `phobert-final_7af872aa3ef23f3b`, `phobert-final_54448baeee413d29`.
Limitations: Early stopping;7/6completed epochs. Not interpolated per-step loss.
PNG SHA256: `cea9c32e478f06cab36bcf899b29a67c400b70486886a2e580d16b474d16a6b0`; SVG SHA256: `047685d4d132cd0e7ff1874d2db57408c1c30b837ae13ea23c135a2073338bb9`.

## 03_aspect_heatmap — Per-aspect F1, not scalar-cell panels

[PNG](reports/defense/figures/03_aspect_heatmap.png) · [SVG](reports/defense/figures/03_aspect_heatmap.svg)

Dataset: VLSP2018 Restaurant; split: TEST; n: 500.
Metric: Aspect-specific mentioned-pair micro-F1, mean across seeds.
Source run IDs: `baseline-retraining_fdad689de1142a4e`, `baseline-retraining_1ef7ac93317d6809`, `baseline-retraining_d6a8fa0911ac4961`, `baseline-retraining_10a60ee8d68c5620`, `baseline-retraining_ba2a5bfcff265ea6`, `baseline-retraining_75ded5c47c1dea6d`, `phobert-final_7af872aa3ef23f3b`, `phobert-final_54448baeee413d29`.
Limitations: Rare polarity/aspect supports limit reliability.
PNG SHA256: `1cd28602304db685a88416b3fc5d0205aa558b22430f2785206f2ce3a5f04d5a`; SVG SHA256: `095788760c252f7d96113ea22e0dc5f681f390d2d0de29705fc20365846e1e66`.

## 04_confusion_matrix — One confusion-matrix heatmap

[PNG](reports/defense/figures/04_confusion_matrix.png) · [SVG](reports/defense/figures/04_confusion_matrix.svg)

Dataset: VLSP2018 Restaurant; split: TEST; n: 500reviews /6000correlated slots.
Metric: Actual four-state count matrix, seed42.
Source run IDs: `phobert-final_7af872aa3ef23f3b`.
Limitations: Slots within a review are correlated; dominant absent state.
PNG SHA256: `f02f24ffb5edf68aed41afafb3a97d4df84ac22c8422ac267abe5819b9340b05`; SVG SHA256: `09caee6dedbc34663ff884eb2f053a21e25102595de2f76eacc13285ed427803`.

## 05_phobert_selection — PhoBERT validation selection

[PNG](reports/defense/figures/05_phobert_selection.png) · [SVG](reports/defense/figures/05_phobert_selection.svg)

Dataset: VLSP2018 Restaurant; split: TRAIN / clean DEV; n: 2961 /1252.
Metric: Best DEV mentioned pair micro-F1 in8bounded trials.
Source run IDs: `phobert-hyperparameter-search_0f405756bb28e558`, `phobert-hyperparameter-search_2f260cf79bd05fe9`, `phobert-hyperparameter-search_49596fc46a67b872`, `phobert-hyperparameter-search_78a2d3477ac0d3c1`, `phobert-hyperparameter-search_7d5c4ef2a7d76b6a`, `phobert-hyperparameter-search_8863a6be09eae490`, `phobert-hyperparameter-search_daee9b8b67cb0c61`, `phobert-hyperparameter-search_e242afc208c854df`.
Limitations: Max3epochs/trial; staged one-factor search, not global optimum.
PNG SHA256: `13147ccc514f4627cbfa369b280688f5e3e008c7bd94694eec5d4ab2d7279d08`; SVG SHA256: `7cdcabdec1f0f06a354e72bd36dcb3d4a2f1de24dc63fac8bdae8c1cdae2b01d`.

## 06_qwen_validation — Qwen v2: rank, alpha and learning rate

[PNG](reports/defense/figures/06_qwen_validation.png) · [SVG](reports/defense/figures/06_qwen_validation.svg)

Dataset: sql_weak_v2; split: pilot TRAIN / DEV; n: 64 /16.
Metric: Best target-token DEV loss in6actual trials.
Source run IDs: `qwen-qlora-sweep_3201eda022a2e87b`, `qwen-qlora-sweep_e2119423740e8c82`, `qwen-qlora-sweep_0de5bcf2feda75c6`, `qwen-qlora-sweep_fe7549d60813435e`, `qwen-qlora-sweep_96840e680ac8347f`, `qwen-qlora-sweep_459210e6233e69c1`.
Limitations: Weak authored data; alpha=2rank, not independent alpha sweep. V1invalid.
PNG SHA256: `78769aee020080a84071876fb5d1481cda4800ce23e8c21a6c22a200d3c9b502`; SVG SHA256: `0e09c232989adbb410f1ac13a637494ec1465b37594eda8dcacb75848143a5ec`.

## 07_qwen_training — Qwen v2: actual training history

[PNG](reports/defense/figures/07_qwen_training.png) · [SVG](reports/defense/figures/07_qwen_training.svg)

Dataset: sql_weak_v2; split: TRAIN / DEV; n: 128 /16.
Metric: Observed optimizer-step train losses, epoch DEV loss and LR.
Source run IDs: `qwen-qlora-final_b1d56d4ca0f1671a`.
Limitations: One primary seed; cumulative loss resets each epoch; no invented batch losses.
PNG SHA256: `bbfe59042acbd018c7f261d415c955ed9abe2d97db1b7cabc274ce4c803d3e55`; SVG SHA256: `5d0638bc531e83dd8975c6be8c03f0495d30f8d86227236e46cba67e7a35c23a`.

## 08_qwen_test — Qwen v2: preserve the negative result

[PNG](reports/defense/figures/08_qwen_test.png) · [SVG](reports/defense/figures/08_qwen_test.svg)

Dataset: sql_weak_v2; split: locked corrective TEST; n: 24cases /2realized families.
Metric: Result equality over all eligible questions; SQLite executable is NOT grammar-only parsing.
Source run IDs: `qwen-before-after_32ce54069e368319`, `qwen-before-after_1991069d3fa01139`, `qwen-before-after_b92fea2bb11b6b1d`.
Limitations: V1invalid; corrective TEST, not pristine/human QA. 12untuned cases match only after output-case normalization; official0/24 unchanged. Cap96.
PNG SHA256: `f44ebfca710f51a87f603fa3ce69e4278eee92047522489fd123ec2b4f7df5d1`; SVG SHA256: `256187fa58c36c8ef1d8a32739783956e40bf0c2454926992c0a693314b17cb0`.

## 09_retrieval — BM25 versus Dense versus Hybrid

[PNG](reports/defense/figures/09_retrieval.png) · [SVG](reports/defense/figures/09_retrieval.svg)

Dataset: VLSP human-aspect-derived closed pool; split: TEST corpus; n: 500reviews /36queries.
Metric: Review-level Recall@10, MRR and nDCG@10.
Source run IDs: `retrieval-chunking_64dd7fe826f0e145`, `retrieval-chunking_b1c1e5f4d8d10c7e`, `retrieval-chunking_d1496ed4c2297362`.
Limitations: Not full-corpus Foody recall or independent query gold; Hybrid superiority not established.
PNG SHA256: `a58bddc38de61cb34880cc01716fedfd96fec3b6d65573e033b71e851949cbd3`; SVG SHA256: `84b1618713251316f820fdf9c3b6fd97d910efdd3b6700fc39991a7b3dd5fc2b`.

## 10_chunking — Chunking cost and truncation

[PNG](reports/defense/figures/10_chunking.png) · [SVG](reports/defense/figures/10_chunking.svg)

Dataset: VLSP derived-query experiment; split: TEST corpus; n: 500.
Metric: Chunk count and over-limit chunk fraction under actual128-token encoder.
Source run IDs: `retrieval-chunking_d1496ed4c2297362`, `retrieval-chunking_821c9cd59c920694`, `retrieval-chunking_b93a42c0381a4b45`, `retrieval-chunking_a4c774b0cc60e7f6`, `retrieval-chunking_3faf600d649ca356`, `retrieval-chunking_7acfc66274d73129`, `retrieval-chunking_649525bd2ae7a57f`.
Limitations: Windows count content tokens plus2specials;256/512windows still truncate. Cache timings not fresh indexing latency.
PNG SHA256: `8a1866cbb1cd2c85928fc462170706c70fa0f4e11dc0d81e68988b7d523ee03c`; SVG SHA256: `24a0fec1981bdecf8a0e8f216198a75c6f800a025e8e4dfd17f92fceb410a28d`.

## 11_sql_fallback — Raw generation versus verified fallback

[PNG](reports/defense/figures/11_sql_fallback.png) · [SVG](reports/defense/figures/11_sql_fallback.svg)

Dataset: v2weak proxy + historical frozen50; split: separate NEW / HISTORICAL; n: 24each; Sales25 /Cross25 /raw15.
Metric: Historical functional acceptance differs from conditional raw model SQL success.
Source run IDs: `qwen-before-after_32ce54069e368319`, `qwen-before-after_1991069d3fa01139`, `qwen-before-after_b92fea2bb11b6b1d`.
Limitations: Historical live stack NOT rerun. Different datasets/denominators. C19unresolved.
PNG SHA256: `4ce23f1867179e1b2f90ea4fa5733f4a2cdca29101bc2cc2531082802d038105`; SVG SHA256: `359987db9e5e49a9a38f1112997c4cfe8dcf740eb65892a3a6d5149e63c6bdb0`.

## 12_system_latency_tokens — Latency and token statistics with boundaries

[PNG](reports/defense/figures/12_system_latency_tokens.png) · [SVG](reports/defense/figures/12_system_latency_tokens.svg)

Dataset: VLSP TEST +sql_weak_v2; split: TEST; n: 500perclassifier /24perSQLcondition.
Metric: Observed batch1 model latency and actual output lengths.
Source run IDs: `baseline-retraining_fdad689de1142a4e`, `baseline-retraining_1ef7ac93317d6809`, `baseline-retraining_d6a8fa0911ac4961`, `baseline-retraining_10a60ee8d68c5620`, `baseline-retraining_ba2a5bfcff265ea6`, `baseline-retraining_75ded5c47c1dea6d`, `phobert-final_7af872aa3ef23f3b`, `phobert-final_54448baeee413d29`, `qwen-before-after_32ce54069e368319`, `qwen-before-after_1991069d3fa01139`, `qwen-before-after_b92fea2bb11b6b1d`.
Limitations: Different CPU/GPU hardware; excludes segmentation/network/SQL/cleanup. No service SLO claim.
PNG SHA256: `2040f66eca0a8be54a5a4175d0e9364db2e9ed4a0db59e8b352a48589a72a5ae`; SVG SHA256: `06afaa4d58b1bad1b6830ac1807fad41939faa011f221e988c4e94996d0494ac`.

## No fabricated figures

Incomplete base/few-shot/RAG conditions are status rows, not invented quality bars. SQL-v1 is excluded from quality figures. No full-corpus retrieval recall, full semantic hallucination score, independent human QA, cloud SLO or new live-service latency chart exists. Historical fallback metrics are explicitly labeled and use different denominators.
