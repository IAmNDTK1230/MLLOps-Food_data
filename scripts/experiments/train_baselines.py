import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from src.experiments.absa.baselines import run
from src.experiments.absa.data import freeze, load
from src.experiments.phobert.preprocess import prepare, setup

if __name__ == "__main__":
    freeze()
    setup()
    rows, m = load()
    texts, pre_id = prepare(rows, m["files"][0]["sha256"], "vncorenlp")
    protocol = {
        "dataset_sha256": m["files"][0]["sha256"],
        "preprocessing": "vncorenlp",
        "preprocessing_sha256": pre_id,
        "seed": 42,
    }
    for kind in ["lr", "svm"]:
        result = run(kind, rows, texts, protocol)
        print(
            json.dumps(
                {
                    k: result[k]
                    for k in [
                        "model",
                        "exact_match",
                        "micro_f1",
                        "macro_f1",
                        "mentioned_micro_f1",
                        "mentioned_macro_f1",
                    ]
                }
            ),
            flush=True,
        )
