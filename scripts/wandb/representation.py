"""Future logging contract: genuine axes, final summaries, tables and matrix plots."""

import math

EXCLUDED = {
    "config",
    "protocol",
    "software",
    "history",
    "per_aspect",
    "confusion_matrix",
    "polarity_confusion",
}


def numeric_scalars(value, prefix=""):
    if isinstance(value, dict):
        for key, item in value.items():
            if key not in EXCLUDED:
                yield from numeric_scalars(item, prefix + "/" + key if prefix else key)
    elif isinstance(value, (int, float, bool)) and math.isfinite(value):
        yield prefix, value
    # Lists/matrices are never exploded into individual summary metric keys.


def log_training_history(run, rows, group):
    if group not in {
        "phobert-final",
        "phobert-hyperparameter-search",
        "qwen-qlora-sweep",
        "qwen-qlora-final",
    }:
        return 0
    run.define_metric("epoch")
    run.define_metric("global_step")
    run.define_metric("train_epoch/*", step_metric="epoch")
    run.define_metric("validation_epoch/*", step_metric="epoch")
    run.define_metric("optimizer/*", step_metric="global_step")
    count = 0
    for row in rows:
        if row.get("epoch") is not None:
            values = {"epoch": row["epoch"]}
            for source, target in [
                ("train_loss", "train_epoch/loss"),
                ("training_loss", "train_epoch/loss"),
                ("dev_loss", "validation_epoch/loss"),
                ("evaluation_loss", "validation_epoch/loss"),
                ("dev_pair_micro_f1", "validation_epoch/mentioned_pair_micro_f1"),
                ("dev_micro_f1", "validation_epoch/slot_micro_f1"),
            ]:
                if row.get(source) is not None:
                    values[target] = row[source]
            if len(values) > 1:
                run.log(values)
                count += 1
        elif row.get("gradient_norm") is not None:
            step = row.get("global_step", row.get("step"))
            if step is None:
                continue
            values = {"global_step": step}
            for source, target in [
                ("training_loss", "loss_epoch_mean_to_date"),
                ("gradient_norm", "gradient_norm_preclip"),
                ("learning_rate", "learning_rate"),
                ("tokens_processed", "tokens_processed"),
                ("tokens_per_second", "tokens_per_second"),
                ("gpu_allocated_bytes", "gpu_allocated_bytes"),
                ("gpu_peak_bytes", "gpu_peak_bytes"),
            ]:
                if row.get(source) is not None:
                    values["optimizer/" + target] = row[source]
            run.log(values)
            count += 1
    return count


def log_final_representation(run, result, wandb_module):
    for key, value in numeric_scalars(result):
        run.summary["results/" + key] = value
    metrics = result.get("test_metrics", result)
    matrix = metrics.get("confusion_matrix")
    aspects = metrics.get("per_aspect")
    if isinstance(aspects, list) and aspects:
        columns = ["aspect", "precision", "recall", "f1", "support"]
        run.log(
            {
                "comparison/per_aspect": wandb_module.Table(
                    columns=columns, data=[[r.get(c) for c in columns] for r in aspects]
                )
            }
        )
    if isinstance(matrix, list) and len(matrix) == 4 and all(len(r) == 4 for r in matrix):
        classes = ["Absent", "Positive", "Negative", "Neutral"]
        data = [[classes[i], classes[j], int(matrix[i][j])] for i in range(4) for j in range(4)]
        table = wandb_module.Table(columns=["Actual", "Predicted", "nPredictions"], data=data)
        run.log(
            {
                "plots/confusion_matrix": wandb_module.plot_table(
                    vega_spec_name="wandb/confusion_matrix/v1",
                    data_table=table,
                    fields={
                        "Actual": "Actual",
                        "Predicted": "Predicted",
                        "nPredictions": "nPredictions",
                    },
                    string_fields={"title": "Four-state counts;500reviews /6000correlated slots"},
                )
            }
        )
