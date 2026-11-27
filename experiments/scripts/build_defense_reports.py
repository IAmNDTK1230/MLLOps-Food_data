"""Evidence-driven Vietnamese defense reports; incomplete stages stay explicitly incomplete."""

import json
import statistics

from experiments.scripts.common import (  # Compatibility export; preserve the original module namespace.
    CAMPAIGN,
    ROOT,
    RUNS,
    csv_write,
    sha,
)
from experiments.scripts.common import write as write

OUT = ROOT / "reports/defense"
OUT.mkdir(parents=True, exist_ok=True)


def read(path, default=None):
    p = ROOT / path
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else default


def md(name, text):
    (OUT / name).write_text(text.strip() + "\n", encoding="utf-8")


def table(rows, columns):
    return "\n".join(
        ["| " + " | ".join(columns) + " |", "|" + "|".join("---" for _ in columns) + "|"]
        + [
            "| " + " | ".join(str(r.get(c, "N/A")).replace("|", "/") for c in columns) + " |"
            for r in rows
        ]
    )


def command_for(initial):
    g = initial["group"]
    ds = initial["protocol"].get("dataset")
    c = initial["config"]
    if g == "baseline-retraining":
        module = "train_campaign_baselines"
    elif g.startswith("phobert-") and g != "phobert-token-resource-audit":
        module = "train_campaign_phobert"
    elif g.startswith("qwen-qlora"):
        module = (
            "qwen_campaign_v2 train"
            if ds == "sql_weak_v2"
            else "qwen_weak_campaign (V1 INVALIDATED)"
        )
    elif g == "qwen-before-after":
        module = (
            "qwen_followup"
            if ("fewshot" in c.get("condition", "") or "pretrained" in c.get("condition", ""))
            else "qwen_campaign_v2 evaluate"
            if ds == "sql_weak_v2"
            else "qwen_weak_campaign / qwen_adapter_evaluate (V1 INVALIDATED)"
        )
    elif g == "rag-ablation":
        module = "qwen_followup"
    elif g == "retrieval-chunking":
        module = "retrieval_campaign"
    elif g == "retrieval-statistics":
        module = "retrieval_statistics"
    elif g == "text-to-sql":
        module = "sql_pair_statistics"
    elif g == "statistical-analysis":
        module = "analyze_campaign"
    elif g == "sql-reference-quality-audit":
        module = "build_sql_weak_v2"
    elif g == "cross-analysis-readonly-audit":
        module = "audit_historical_c19; record_audit_runs (backfilled evidence)"
    elif g == "dataset-audit":
        module = "audit_campaign; record_audit_runs (backfilled evidence)"
    elif g == "original-corpus-audit":
        module = "audit_extensions; record_audit_runs (backfilled evidence)"
    elif g == "phobert-token-resource-audit":
        module = "phobert_token_resource_audit; record_audit_runs (backfilled evidence)"
    else:
        module = "see source_manifest"
    return "python -m experiments.scripts." + module


def split_for(initial, key, result):
    g = initial["group"]
    ds = initial["protocol"].get("dataset", "")
    if g.startswith("retrieval"):
        return "Clean DEV1252 selects RRF; TEST corpus500 /36derived queries"
    if g == "rag-ablation":
        return "VLSP TEST500 pool;6derived queries /condition"
    if ds.startswith("sql_weak_"):
        return (
            "DEV16 /pilot TRAIN64 or full TRAIN128"
            if "qlora" in g
            else "TEST24 corrective weak SQL"
            if ds == "sql_weak_v2"
            else "TEST24 INVALID_REFERENCE_SEMANTICS"
        )
    if "dev" in key or initial["config"].get("phase") == "validation":
        return "Clean VLSP DEV1252"
    if "train" in key:
        return "VLSP TRAIN2961"
    if "n_test" in result or "test_metrics" in result or "test" in key:
        return "Fixed VLSP TEST500"
    return "Audit/configuration scope: see initial manifest"


def main():
    bases = read(f"experiments/evaluations/{CAMPAIGN}_baseline_results.json", [])
    phis = read(f"experiments/evaluations/{CAMPAIGN}_phobert_results.json", [])
    retrieval = read(f"experiments/evaluations/{CAMPAIGN}_retrieval_results.json", [])
    q = read(f"experiments/evaluations/{CAMPAIGN}_qwen_before_after_v2.json")
    follow = read(f"experiments/evaluations/{CAMPAIGN}_qwen_followup_v2.json")
    audit = read("experiments/datasets/manifests/campaign_dataset_audit.json")
    stats = read(f"experiments/evaluations/{CAMPAIGN}_paired_statistics.json", [])
    figures = read("experiments/reports/figure_manifest.json", [])
    links = {r["run_id"]: r for r in read("experiments/manifests/wandb_runs.json", [])}
    summary = []
    for kind in ["lr", "svm"]:
        runs = [r for r in bases if r["kind"] == kind]
        values = [r["mentioned_micro_f1"] for r in runs]
        summary.append(
            {
                "Model": kind.upper(),
                "Seeds": ",".join(str(r["seed"]) for r in runs),
                "TEST n": 500,
                "Pair micro-F1 mean": f"{statistics.mean(values):.6f}",
                "Sample SD": f"{statistics.stdev(values):.6f}",
            }
        )
    values = [r["test_metrics"]["mentioned_micro_f1"] for r in phis]
    summary.append(
        {
            "Model": "PhoBERT",
            "Seeds": ",".join(str(r["config"]["seed"]) for r in phis),
            "TEST n": 500,
            "Pair micro-F1 mean": f"{statistics.mean(values):.6f}",
            "Sample SD": f"{statistics.stdev(values):.6f}",
        }
    )
    sentiment = table(summary, list(summary[0]))
    retrieve_table = table(
        [
            {
                k: r[k]
                for k in [
                    "scheme",
                    "mode",
                    "n_queries",
                    "recall_at_10",
                    "mrr",
                    "ndcg_at_10",
                    "chunks",
                    "over_limit_chunks",
                ]
            }
            for r in retrieval
        ],
        [
            "scheme",
            "mode",
            "n_queries",
            "recall_at_10",
            "mrr",
            "ndcg_at_10",
            "chunks",
            "over_limit_chunks",
        ],
    )
    quantum = []
    if q:
        quantum = [q["before"], q["after"]]
    if follow:
        quantum = [
            follow["pretrained"],
            *quantum,
            follow["fewshot_before"],
            follow["fewshot_after"],
        ]
    qtable = (
        table(
            quantum,
            [
                "condition",
                "n",
                "model_sql_attempt_coverage",
                "model_sql_success_conditional_on_attempt",
                "execution_correct_over_all_eligible",
                "sql_exact_match",
                "latency_p50_ms",
            ],
        )
        if quantum
        else "RUNNING: chưa có kết quả Qwen hoàn chỉnh."
    )
    ragtable = (
        table(
            follow["rag"],
            [
                "condition",
                "n",
                "raw_policy_valid_rate",
                "supported_answer_coverage",
                "abstention_rate",
                "citation_gold_proxy_success_over_all",
            ],
        )
        if follow
        else "Chưa có ledger hoàn chỉnh: không suy diễn kết quả từ mã nguồn."
    )
    token_audit = read("experiments/manifests/phobert_token_resource_audit.json", {})
    common = "Campaign `defense_20261124_v1`. Kết quả mới nằm riêng trong `experiments/`; không triển khai lên production. Nguồn số liệu: immutable run manifests, numeric prediction ledgers và SHA256. Không có Git commit trong bản giải nén; source snapshot sau chạy không thay thế được pre-run commit. Các bảng SQL/RAG là proxy có phạm vi được ghi rõ, không phải acceptance production."
    sections = [
        (
            "Mục tiêu nghiên cứu",
            "Đo lợi ích và chi phí của phân loại ABSA, QLoRA, retrieval và guardrails bằng các điều kiện có thể truy vết. Tách chất lượng mô hình, khả năng hệ thống trả lời bằng fallback, và chất lượng ngữ nghĩa độc lập.",
        ),
        (
            "Nguồn gốc dữ liệu",
            "VLSP2018 Restaurant: 4751 đánh giá, human labels 12 khía cạnh ×4 trạng thái. TRAIN2961/DEV1290/TEST500; pinned mirror đã đối chiếu original project. Raw SHA256 `"
            + audit["vlsp"]["dataset_sha256"]
            + "`. VN-MSA-Sar lịch sử là sentiment 3 lớp theo khía cạnh, khác bài toán VLSP; original saved data/splits hiện thiếu nên không thay bằng Foody predictions. Xem DATASET_AUDIT.md và manifest đầy đủ.",
        ),
        (
            "Tiền xử lý",
            "Dùng cached VnCoreNLP đã có, không silently fallback raw. Audit phát hiện 38 exact TRAIN–DEV duplicates; selection DEV còn1252; file split gốc không sửa. TRAIN–TEST và DEV–TEST exact overlap=0; nearest TRAIN cosine≥.95 ở TEST=0. Alphanumeric alignment audit ghi nhận khác biệt do chuẩn hóa vị trí dấu tiếng Việt và ký tự, không mặc định coi mọi khác biệt là đảo dòng. Cache hash được khóa; cần kiểm tra thủ công các Unicode artifacts trước triển khai mới.",
        ),
        (
            "Giao thức huấn luyện và đánh giá",
            "TF-IDF fit TRAIN; class weights chỉ TRAIN. Classical/PhoBERT selection chỉ clean DEV. Slot macro-F1 là macro4states trên flattened slots; mentioned macro-F1 là macro36binary aspect-polarity pairs. TEST cố định500 và không dùng chọn seed/config. Final classical3 seeds mỗi mô hình, neural2 seeds. Paired bootstrap resample review, không giả6000 aspect slots độc lập. Các historical results giữ nguyên nhãn lịch sử.",
        ),
        (
            "Baseline models",
            "Đã thực thi6 cấu hình LR và6 SVM, mỗi cấu hình12 đầu phân loại; giới hạn vocabulary30k (compact15k), unigram/bigram, C, min_df, max_df, class weighting. Chọn clean DEV rồi train3 seeds42/123/2026 mỗi loại.\n\n"
            + sentiment,
        ),
        (
            "PhoBERT và fine-tuning",
            "Official `vinai/phobert-base-v2` revision86cd7fd4c148980922ac11a2cf5e257f2ba639e1; CLS/dropout.1/12×4 heads, full fine-tune FP32. 8 bounded trials max3epochs, chọn LR5e-5/length256/batch8/wd.01/warmup.1 bằng DEV. Final max8epochs/patience2, 2seeds; actual best epoch và completed_epochs trong manifests. Không ghi đè accepted `models/phobert_absa/absa.pt`. Model card v2 là AGPL-3.0; không suy license MIT từ bản v1.",
        ),
        (
            "Các giai đoạn Qwen",
            "Tách base pretraining (Qwen2.5-3B), upstream instruction tuning (Qwen2.5-3B-Instruct), và adapter QLoRA mới trên Instruct. Checkpoint GGUF accepted chỉ là operational reference, không so GGUF với HF FP16 để quy kết tác động fine-tune. Official safetensors của hai upstream model đã tải, pin revision và kiểm SHA từng shard; xem qwen_upstream_sources.json.",
        ),
        (
            "QLoRA Qwen",
            "NF4 double quantization / FP16 compute, frozen base, assistant-only loss mask, activation checkpointing, micro1/accum8, seed42. Pilot64 weak SQL train/DEV16, LR5e-5/1e-4/2e-4 rồi rank16/32 và dropout0; full selected train128 max2epochs. Không dùng TEST loss/execution chọn adapter. "
            + (
                "Đã hoàn thành; selected rank="
                + str(q["selected_adapter"]["config"]["rank"])
                + ", adapter SHA256 `"
                + q["selected_adapter"]["adapter_sha256"]
                + "`."
                if q
                else "Kết quả hoàn chỉnh chưa xuất hiện; trạng thái RUNNING, không gọi là thành công từ script."
            ),
        ),
        (
            "Tokenization và context length",
            "Phân biệt PhoBERT256, Qwen sequence length theo TRAIN/DEV token max và encoder MiniLM effective128. Tokenizer loader thực tế chặn128 dù config model_max_length512. Portable20490 có3080 documents vượt128, discarded236623tokens; original20530 có3094 vượt128 (read-only audit extension). Không suy512-token model capacity thành512-token operational embedding.",
        ),
        (
            "Phương pháp chunking",
            "7 schemes: review;128/0;128/32;256/0;256/32;512/0;512/64. Giữ chunk offsets/content hash/document ID/citations riêng; không chunk xuyên review; deduplicate chunk hits về review trước tính metric. Window được đếm theo content subwords; tokenizer thêm2special tokens nên window128 cũng có thể bị cắt2tokens bởi encoder128. Windows lớn vẫn chịu encoder128 nên báo truncated chunks thực tế. Không viết lại accepted Chroma/BM25.",
        ),
        (
            "Lựa chọn embedding",
            "Dùng đúng Qdrant MiniLM ONNX-Q accepted,384chiều, model SHA634d0f66c29dc934c8fa72b8a4fe91dd4d420a22f1d82a241058d4316e659a99. CPU2threads, normalized cosine. Đây là kiểm định chunking với encoder cố định, chưa so nhiều embedding models. Các index mới SQLite FTS5 / exact dense NPZ là experimental, không tương đương production HNSW latency.",
        ),
        (
            "Đánh giá retrieval",
            "Cluster bootstrap review condition: Hybrid−BM25 nDCG@10 delta+.03378,95%CI[−.00791,.07763]; Hybrid−Dense delta−.01669,95%CI[−.05108,.01799]. Cả hai CI chứa0 nên không khẳng định Hybrid ưu thế thống kê. 12aspect clusters,5000resamples; xem retrieval_cluster_intervals.json. Closed-pool DEV1252/TEST500 từ VLSP;36 query templates có qrels dẫn xuất từ human aspect/polarity labels. Đây không phải independent human query judgments và không phải full-corpus Foody recall. RRF k10/60/100, BM25weight.5/.7 chọn DEV nDCG@10 trước TEST; không chọn chiến lược production theo TEST. Query templates giống nhau ở DEV/TEST; corpus reviews khác, nên không đo generalization sang loại câu hỏi độc lập.\n\n"
            + retrieve_table,
        ),
        (
            "Phương pháp RAG",
            "Cùng held-out query IDs, context và decoding giữa trước/sau adapter. Bounded structured-verdict proxy dùng complete short reviews ≤400chars, tối đa4 context reviews. Labels chỉ dùng chấm citation alignment, không đưa vào index/prompt và không dùng validator quyết định. Giá trị citation ID tồn tại khác với bằng chứng ngữ nghĩa cho mệnh đề.",
        ),
        (
            "Ablation RAG",
            "Điều kiện direct, BM25, dense, hybrid, hybrid+weak gate, hybrid+validator, fine-tuned hybrid+validator. Báo raw JSON/citation policy, coverage, abstention và citation-gold proxy riêng. Không gọi proxy này là độ chính xác câu trả lời tiếng Việt tự do hay hallucination rate.\n\n"
            + ragtable,
        ),
        (
            "Text-to-SQL",
            "V1 đã INVALIDATED: predicates uppercase phân biệt hoa/thường trên dữ liệu chủ yếu title-case làm references sai. Agreement12/24→0/24 của v1 không là business accuracy. V2 sửa predicates UPPER và schema vocabulary cho cả before/after; Python aggregates kiểm độc lập168references. Giữ nguyên memberships và IDs, thay26TRAIN/14DEV/5TESTanswers. Đây là corrective re-evaluation sau v1 test exposure, không phải pristine test. Realized families TRAIN5/DEV2/TEST2; danh sách allowed v1 không là coverage thực tế. Weak SQL dataset TRAIN128/DEV16/TEST24, split entity/scenario/time; references thực thi read-only trên SQLite snapshot405409orders. Không chứa customer names/reviews. Không phải PostgreSQL production benchmark hay human gold. Attempt coverage, success conditional-on-attempt và execution/all eligible là ba mẫu số khác nhau. Trường legacy `unsafe_query_rate` của runner ban đầu là tỷ lệ output không phải safe SELECT (kể cả abstention); không dùng nó như tỷ lệ thực thi SQL nguy hiểm.\n\n"
            + qtable,
        ),
        (
            "Cross Analysis",
            "Nguồn historical frozen50: Sales25/25 functional, Cross24/25; raw model SQL7/15=46.7% trong conditional generation cohort, không phải49/50 raw SQL. C19 vẫn FAIL semantic evidence: citation chỉ nói đơn bị hủy, saved FoodQuality inference không chứng minh chất lượng món. Audit chỉ đọc saved responses, không chạy lại live service khi Docker unavailable, không sửa canonical labels. Không suy tương quan hoặc doanh thu tăng thành nguyên nhân do món ăn.",
        ),
        (
            "So sánh mô hình",
            "Mới: "
            + sentiment
            + "\n\nHistorical campaign: PhoBERT pairF1≈.69950, LR≈.63212, SVM≈.62135. Các số mới dùng clean DEV, bounded search chọnLR5e-5 và early stopping; không thay số lịch sử hay gán khác biệt cho một yếu tố duy nhất. Production checkpoint nguồn training chưa chứng minh bằng thí nghiệm mới này.",
        ),
        (
            "Lý do chọn tham số",
            "Selected values là best trong search đã chạy theo DEV, không phải tối ưu toàn cục. Batch/sequence chịuVRAM6GiB; rank/alpha/LR/dropout có pilot evidence; NF4 giảm memory nhưng không mặc định giữ nguyên chất lượng. Thiết kế patience, seed count, bootstrap repetitions và số query là quyết định thực nghiệm, không có chứng minh tối ưu. Xem HYPERPARAMETER_JUSTIFICATION.md.",
        ),
        (
            "Phân tích thống kê",
            table(
                stats,
                [
                    "comparison",
                    "n",
                    "delta_pair_micro_f1",
                    "ci95_low",
                    "ci95_high",
                    "bootstrap_repetitions",
                ],
            )
            + "\n\n5000 paired row bootstraps,95%percentile, seed20261124. Classical3seeds deterministic outputs nên SD0 không đồng nghĩa mô hình ổn định mọi phân phối. PhoBERT2seeds chưa đủ ước lượng seed variance mạnh. SQL/RAG tiny weak test không hỗ trợ generalization claim; chưa có human QA CI đáng tin cậy.",
        ),
        (
            "Tài nguyên",
            "Ryzen7 6800H, RAM~15.3GiB, RTX3060Laptop6144MiB. Actual Torch2.9.1+cu126/CUDA12.6; package inventory có duplicate unused CPU Torch2.15; initial run manifests đã ghi2.9.1+cu126, supplemental runtime verification không sửa history. PhoBERT final≈3GiB allocated peak; Qwen measured peaks theo run manifests (không phải toànGPU/WDDM resident memory). Latency baselines CPU vs neuralGPU không là equal-hardware comparison. Xem experiments/EXECUTION_PLAN.md.",
        ),
        (
            "Phân tích lỗi",
            "C19 semantic mismatch; original data/splits của VN-MSA/relevance thiếu; unknown human QA; encoder truncation. QLoRA initial freeVRAM5.3GiB guard và tokenizer BatchEncoding lỗi trước training, được sửa dựa budget/API rõ ràng; không tính là completed training. UTF8 logger được sửa; W&B metric backfill không phải training rerun. Chưa reset hoặc tái gắn nhãn dữ liệu production để làm metric đẹp.",
        ),
        (
            "Threats to validity",
            "DEV exact duplicates được loại selection; sensitivity near duplicates còn cần diễn giải. Frozen500 reviews và12aspect có tương quan; nhỏ/imbalance; annotation ambiguity. Model-generated Foody labels không độc lập. Weak SQL templates/operator overlap, RAG aspect-derived questions và short-context subset làm proxy dễ hơn human QA. Adapter chỉ SQL, có thể làm giảm task khác; không suy finetuning thay thế retrieval.",
        ),
        (
            "Tái lập và giới hạn",
            "Run IDs, configs, checkpoint/dataSHA, membership hashes, predictions và W&B links được liên kết trong CSV traceability. Resume chỉ versioned experiment paths, không ghi accepted models. NoGit/pre-run full-source snapshot thiếu; GPU memory constrained; Docker live benchmark không chạy. Private Colab notebook/transport được chuẩn bị và AST-checked, chưa thực thi Colab hay xác minh import từ remote thật. Xem reproduction guide và evidence gaps.",
        ),
        (
            "Kết luận và hướng tiếp theo",
            "PhoBERT mới vượt classical baselines trên fixed VLSP task; kết luận chỉ theo dataset/protocol này. Qwen/Hybrid/RAG phải dùng số thực trong bảng, không mặc định improve. Cần canonical VN-MSA saved memberships, independent human relevance/QA, kiểm nhãn FoodQuality cancellation-only, paired full-context retrieval judgment, thêm neural seeds và acceptance live service được cấp tài nguyên trước quyết định deployment. Không có thay đổi production hoặc portable ZIP.",
        ),
    ]
    if token_audit:
        title, body = sections[8]
        sections[8] = (
            title,
            body
            + " PhoBERT TEST:343/500 vượt128tokens,135/500 vượt256tokens (tokenizer-only audit, không load full model). Registered135035184parameters;590592pooler parameters không nối vào objective CLS-head. Token distributions cho TRAIN/DEV/TEST trong phobert_token_resource_audit.json.",
        )
    if q:
        title, body = sections[7]
        sections[7] = (
            title,
            body
            + " Controlled precision: "
            + q.get("control_precision", "see protocol")
            + " Resource caveat: "
            + q.get("resource_conditions", "see protocol"),
        )
    full = ["# Báo cáo thực nghiệm đầy đủ — Foody Intelligence", common]
    for i, (title, body) in enumerate(sections, 1):
        full += ["", f"## {i}. {title}", "", body]
    full += [
        "",
        "## Tài liệu gốc và điều kiện giấy phép",
        "",
        "PhoBERT [paper](https://aclanthology.org/2020.findings-emnlp.92/), [v2 card](https://huggingface.co/vinai/phobert-base-v2) (AGPL-3.0, khác v1 MIT). [Sentence-BERT](https://aclanthology.org/D19-1410/). [RRF original paper](https://cormack.uwaterloo.ca/cormack/cormacksigir09-rrf.pdf). [QLoRA](https://arxiv.org/abs/2305.14314). [Qwen Instruct](https://huggingface.co/Qwen/Qwen2.5-3B-Instruct), [Qwen Base](https://huggingface.co/Qwen/Qwen2.5-3B): Qwen Research License trong snapshot pinned, không mặc định Apache-2.0. [MiniLM ONNX card](https://huggingface.co/Qdrant/paraphrase-multilingual-MiniLM-L12-v2-onnx-Q): Apache-2.0. VLSP original dataset terms và VN-MSA-Sar CC-BY-4.0 card cần tuân riêng. Team authorization không thay license upstream/dataset. Không thay license hoặc phát hành lại model trong campaign này.",
    ]
    md("FULL_EXPERIMENTAL_REPORT_VI.md", "\n".join(full))
    md(
        "PHOBERT_VS_BASELINES.md",
        common + "\n\n" + sentiment + "\n\n" + sections[18][1] + "\n\n" + sections[16][1],
    )
    md(
        "QWEN_PRETRAINED_VS_FINETUNED.md",
        common
        + "\n\n"
        + sections[6][1]
        + "\n\n"
        + sections[7][1]
        + "\n\n"
        + qtable
        + "\n\n"
        + sections[14][1],
    )
    md(
        "RAG_CHUNKING_EXPERIMENTS.md",
        common
        + "\n\n"
        + sections[8][1]
        + "\n\n"
        + sections[9][1]
        + "\n\n"
        + sections[11][1]
        + "\n\n"
        + sections[13][1],
    )
    md(
        "MODEL_SELECTION_JUSTIFICATION.md",
        common
        + "\n\n"
        + sections[16][1]
        + "\n\n"
        + sections[17][1]
        + "\n\nKhông thay model accepted chỉ vì kết quả benchmark mới. Cần independent Foody/domain validation và deployment approval riêng. Bảng retrieval TEST dùng so sánh mô tả, không dùng chọn production configuration.",
    )
    hyper = [
        {
            "Parameter": "TF-IDF/C/class weights",
            "Choice": "manifest LR/SVM selection",
            "Evidence": "12 actual clean DEV trials",
            "Limitation": "6 configs/model, not exhaustive",
        },
        {
            "Parameter": "PhoBERT LR/length/batch/wd/warmup",
            "Choice": "5e-5/256/8/.01/.1",
            "Evidence": "8 actual clean DEV trials",
            "Limitation": "staged one-factor, no test selection",
        },
        {
            "Parameter": "PhoBERT epochs/clip/dropout/patience",
            "Choice": "max8/1.0/.1/2",
            "Evidence": "actual logged epochs, source trainer",
            "Limitation": "protocol heuristic; no separate sweep of every value",
        },
        {
            "Parameter": "QLoRA rank/alpha/LR/dropout",
            "Choice": str(q["selected_adapter"]["config"])
            if q
            else str(
                read(f"experiments/manifests/{CAMPAIGN}_qwen_selection_v2.json", {}).get(
                    "selected", "RUNNING"
                )
            ),
            "Evidence": "6 actual pilot candidates; validation target-token loss",
            "Limitation": "weak data, one seed, pilot64",
        },
        {
            "Parameter": "RRF k and BM25 weight",
            "Choice": "per-scheme DEV selection manifests",
            "Evidence": "6 candidates per scheme",
            "Limitation": "derived-label query proxy; no production-optimum claim",
        },
        {
            "Parameter": "Embedding length/window/overlap",
            "Choice": "fixed encoder128; 7 window schemes",
            "Evidence": "actual runtime tokenizer probe + 21 retrieval conditions",
            "Limitation": "larger chunks still truncate",
        },
        {
            "Parameter": "Bootstrap and seed count",
            "Choice": "5000 paired review draws; classical3/neural2 seeds",
            "Evidence": "actual saved prediction ledgers",
            "Limitation": "budget choice, not an optimal statistical design",
        },
    ]
    md("HYPERPARAMETER_JUSTIFICATION.md", common + "\n\n" + table(hyper, list(hyper[0])))
    gaps = [
        (
            "RESOLVED_V2_V1_INVALID",
            "V1 SQL reference status predicates were case-sensitive and semantically wrong",
            "V1 invalidated; v2 keeps memberships, corrects predicates/schema and independently verifies168references. See SQL_REFERENCE_CORRECTION_V2.md.",
        ),
        (
            "BLOCKED",
            "Original VN-MSA-Sar saved source and exact memberships absent",
            "Do not fabricate splits or replace with inferred Foody labels.",
        ),
        (
            "BLOCKED",
            "Independent human Foody relevance/spam gold absent",
            "No new relevance accuracy/F1 claim.",
        ),
        (
            "BLOCKED",
            "Independent human SQL/grounded/causal QA absent",
            "Weak synthetic SQL and aspect-derived RAG are proxy experiments only.",
        ),
        (
            "SKIPPED",
            "Live production Sales/Cross regression and service latency",
            "Docker unavailable at discovery; historical frozen50 only; accepted services untouched.",
        ),
        (
            "SKIPPED",
            "Colab execution and actual remote-to-local adapter round trip",
            "Notebook/transport statically checked; no authorized remote GPU run happened.",
        ),
        (
            "BLOCKED",
            "Full free-form hallucination, causality and Vietnamese answer quality",
            "Requires independent human evaluation, not stored model tags/citation existence.",
        ),
        (
            "BLOCKED",
            "Strong multiseed QLoRA inference",
            "One actual training seed; tiny weak TEST24; no broad superiority claim.",
        ),
        (
            "BLOCKED",
            "Full pre-run Git/source provenance",
            "Extraction has no Git; initial hashes cover utilities/scorer, post-run snapshot disclosed.",
        ),
        (
            "BLOCKED",
            "Historical C19 semantic evidence mismatch",
            "Cancellation-only citations cannot support food quality; no canonical relabeling.",
        ),
        (
            "SKIPPED",
            "Alternative embedding encoders / production HNSW latency",
            "Fixed accepted encoder, small exact-cosine experimental indexes only.",
        ),
    ]
    md(
        "EXPERIMENT_EVIDENCE_GAPS.md",
        "# Evidence gaps\n\n"
        + table(
            [{"Status": s, "Gap": g, "Action / scope": a} for s, g, a in gaps],
            ["Status", "Gap", "Action / scope"],
        ),
    )
    # Every scalar result links to its own actual run manifest and hashed artifacts.
    old_pair = ROOT / f"experiments/evaluations/{CAMPAIGN}_qwen_before_after.json"
    old_pair_sha = sha(old_pair) if old_pair.exists() else None
    trace = []

    def scalars(value, prefix=""):
        if isinstance(value, dict):
            for key, v in value.items():
                yield from scalars(v, prefix + "." + str(key) if prefix else str(key))
        elif isinstance(value, list):
            for i, v in enumerate(value):
                yield from scalars(v, prefix + "." + str(i))
        elif isinstance(value, (int, float, bool)):
            yield prefix, value

    for p in sorted(RUNS.glob("*/final_manifest.json")):
        r = json.loads(p.read_text(encoding="utf-8"))
        initial = json.loads((p.parent / "initial_manifest.json").read_text(encoding="utf-8"))
        run = r["run_id"]
        result = r["results"]
        refs = ",".join(f["figure"] for f in figures if run in f["run_ids"]) or "Run table"
        link = links.get(run, {}).get("online_url") or "NOT_LOGGED"
        for key, value in scalars(result):
            trace.append(
                {
                    "figure_table": refs,
                    "metric": key,
                    "value": value,
                    "dataset_version": initial["protocol"].get(
                        "dataset", initial["protocol"].get("benchmark", "see initial_manifest")
                    ),
                    "evaluation_split": split_for(initial, key, result),
                    "script_command": command_for(initial),
                    "config_file": str((p.parent / "initial_manifest.json").relative_to(ROOT)),
                    "run_id": run,
                    "evidence_status": (
                        "INVALID_REFERENCE_SEMANTICS"
                        if initial["protocol"].get("dataset") == "sql_weak_v1"
                        or (
                            old_pair_sha is not None
                            and initial["protocol"].get("pair_result_sha256") == old_pair_sha
                        )
                        else "EXECUTED_SEE_SCOPE_AND_LIMITATIONS"
                    ),
                    "checkpoint_sha256": result.get(
                        "checkpoint_sha256",
                        result.get(
                            "adapter_sha256",
                            initial["config"].get(
                                "adapter",
                                initial["config"].get(
                                    "adapter_sha256",
                                    initial["protocol"].get(
                                        "embedding_sha256",
                                        "N/A; upstream source manifest or no model for audit",
                                    ),
                                ),
                            ),
                        ),
                    ),
                    "raw_metric_file": str(p.relative_to(ROOT)),
                    "wandb_link": link,
                    "reproduction_status": r["status"],
                    "artifact_hashes": json.dumps(r["artifacts"], ensure_ascii=True),
                }
            )
    csv_write(OUT / "EXPERIMENT_TRACEABILITY_MATRIX.csv", trace)
    captions = []
    for f in figures:
        captions += [
            "## " + f["figure"] + ". " + f["title"],
            "",
            f["dataset_split_n_conditions"],
            "",
            f["interpretation"] + " Limitation: " + f["limitation"],
            "",
            "Runs: " + ", ".join(f["run_ids"]),
            "",
            f"![{f['figure']}](../../{f['files'][0].replace(chr(92), '/')})",
            "",
        ]
    md("FIGURE_CATALOG.md", "\n".join(captions))
    statuses = [
        (
            "V1 weak SQL reference semantic validation",
            "FAILED",
            "build_sql_weak_v2 / W&B invalidation",
            "V1 invalid, preserved; corrected v2 reference guard passed",
        ),
        (
            "Dataset audit",
            "COMPLETED",
            "audit_campaign + audit_extensions",
            "datasets/manifests/campaign_dataset_audit.json",
        ),
        (
            "Classical training",
            "COMPLETED" if len(bases) == 6 else "RUNNING",
            "train_campaign_baselines",
            "6 final checkpoint/prediction ledgers",
        ),
        (
            "PhoBERT training",
            "COMPLETED" if len(phis) == 2 else "RUNNING",
            "train_campaign_phobert",
            "8 DEV trials +2 final seeds",
        ),
        (
            "Qwen corrected weak SQL QLoRA + evaluation",
            "COMPLETED" if q else "RUNNING",
            "qwen_campaign_v2 train / evaluate",
            "evaluations/" + CAMPAIGN + "_qwen_before_after_v2.json",
        ),
        (
            "Retrieval/chunking proxy",
            "COMPLETED" if len(retrieval) == 21 else "RUNNING",
            "retrieval_campaign",
            "21 condition ledgers, new FTS/dense/citation stores",
        ),
        (
            "Qwen base/prompt/RAG proxy",
            "COMPLETED" if follow else "RUNNING",
            "qwen_followup",
            "evaluations/" + CAMPAIGN + "_qwen_followup_v2.json",
        ),
        (
            "Statistical analysis / figures",
            "COMPLETED" if stats else "RUNNING",
            "analyze_campaign",
            str(len(figures)) + " actual PNG/SVG figure pairs",
        ),
        (
            "W&B logging",
            "COMPLETED"
            if len(links) == len(list(RUNS.glob("*/final_manifest.json")))
            else "RUNNING",
            "scripts.wandb.log_campaign",
            "online run receipts; nested metrics/figures use extra scripts",
        ),
        (
            "Original VN-MSA and human relevance retraining",
            "BLOCKED",
            "none: exact source/splits absent",
            "No substituted dataset or fabricated split",
        ),
        (
            "Live Sales/Cross & production services",
            "SKIPPED",
            "no Docker writes",
            "Historical results labeled, not rerun",
        ),
        (
            "Colab GPU / remote import",
            "SKIPPED",
            "prepared notebook only",
            "No remote execution claim",
        ),
        (
            "Independent full human QA/cloud acceptance",
            "BLOCKED",
            "human references/environment unavailable",
            "No broad model or cloud acceptance claim",
        ),
    ]
    text = (
        "# Experiment execution status\n\n"
        + common
        + "\n\n"
        + table(
            [
                {"Stage": s, "Status": st, "Command / module": c, "Evidence": e}
                for s, st, c, e in statuses
            ],
            ["Stage", "Status", "Command / module", "Evidence"],
        )
        + "\n\nResolved pre-training failures: capacity guard and tokenizer return type; Unicode logger fixed. No failed attempt is counted as a successful training run. See logs and resource plan.\n"
    )
    (ROOT / "EXPERIMENT_EXECUTION_STATUS.md").write_text(text, encoding="utf-8")
    print(
        json.dumps(
            {
                "report_sections": len(sections),
                "traceability_metric_rows": len(trace),
                "figure_pairs": len(figures),
                "completed_runs": len(list(RUNS.glob("*/final_manifest.json"))),
            }
        )
    )


if __name__ == "__main__":
    main()
