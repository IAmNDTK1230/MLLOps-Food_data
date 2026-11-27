"""Finish saved experiments without training, splitting, downloading, or retuning."""

import gc
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import torch

from src.experiments.absa.data import load
from src.experiments.absa.evaluate import evaluate, file_hash
from src.experiments.absa.report import reports
from src.experiments.phobert.model import PhoBERTABSA, predictor, tokenizer
from src.experiments.phobert.preprocess import prepare, setup


def main():
    root = Path("experiments/vlsp2018_absa")
    training = json.loads(
        Path("models/phobert_absa_retrained/training_config.json").read_text(encoding="utf-8")
    )
    if training["completed_epochs"] != 8:
        raise ValueError("Recovered eight-epoch run is incomplete")
    state = json.loads(
        (root / "phobert/checkpoints/training_state.json").read_text(encoding="utf-8")
    )
    if state["best_epoch"] != training["best_epoch"]:
        raise ValueError("Best checkpoint metadata mismatch")
    rows, manifest = load()
    setup()
    texts, pre_id = prepare(rows, manifest["files"][0]["sha256"], "vncorenlp")
    protocol = {
        "dataset_sha256": manifest["files"][0]["sha256"],
        "preprocessing": "vncorenlp",
        "preprocessing_sha256": pre_id,
        "seed": 42,
    }
    if protocol != training["protocol"]:
        raise ValueError("Training and evaluation preprocessing differ")
    baseline = []
    for kind in ["lr", "svm"]:
        result = json.loads(
            (root / f"baseline_{kind}/metrics/test_metrics.json").read_text(encoding="utf-8")
        )
        if any(result["identity"].get(k) != v for k, v in protocol.items()):
            raise ValueError("Baseline membership/preprocessing differs")
        if result["identity"]["model_sha256"] != file_hash(
            root / f"baseline_{kind}/model/model.joblib"
        ):
            raise ValueError("Baseline model changed")
        baseline.append(result)
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    torch.set_num_threads(4)

    def checkpoint(path, name, destination):
        if (destination / "metrics/test_metrics.json").exists():

            def forbidden(values):
                raise RuntimeError("Completed test predictions must not be repeated")

            return evaluate(destination, name, rows, texts, forbidden, protocol, str(device), path)
        model = PhoBERTABSA(pretrained=False)
        model.load_state_dict(torch.load(path, map_location="cpu", weights_only=True), strict=True)
        model.to(device)
        result = evaluate(
            destination,
            name,
            rows,
            texts,
            predictor(model, tokenizer(), device),
            protocol,
            str(device),
            path,
        )
        del model
        gc.collect()
        if device.type == "cuda":
            torch.cuda.empty_cache()
        return result

    phi = checkpoint(
        Path("models/phobert_absa_retrained/absa.pt"), "PhoBERT ABSA", root / "phobert"
    )
    current = checkpoint(
        Path("models/phobert_absa/absa.pt"),
        "Current production PhoBERT",
        root / "current_checkpoint",
    )
    reports([*baseline, phi], current, rows, manifest, training)
    print(
        json.dumps(
            {
                "best_epoch": training["best_epoch"],
                "training_seconds": training["training_seconds"],
                "results": [
                    {
                        k: r[k]
                        for k in [
                            "model",
                            "exact_match",
                            "micro_f1",
                            "macro_f1",
                            "mentioned_micro_f1",
                            "mentioned_macro_f1",
                        ]
                    }
                    for r in [*baseline, phi]
                ],
                "current_checkpoint": {
                    k: current[k]
                    for k in [
                        "exact_match",
                        "micro_f1",
                        "macro_f1",
                        "mentioned_micro_f1",
                        "mentioned_macro_f1",
                    ]
                },
            }
        ),
        flush=True,
    )


if __name__ == "__main__":
    main()
