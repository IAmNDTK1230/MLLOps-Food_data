import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from src.experiments.absa.data import freeze, load, save
from src.experiments.phobert.preprocess import prepare, setup
from src.experiments.phobert.train import DEFAULT, train


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--device", default="auto")
    p.add_argument("--epochs", type=int, default=8)
    p.add_argument("--batch-size", type=int, default=8)
    p.add_argument("--learning-rate", type=float, default=2e-5)
    p.add_argument("--preprocessing", choices=["vncorenlp", "raw"], default="vncorenlp")
    p.add_argument("--resume", action="store_true")
    args = p.parse_args()
    freeze()
    if args.preprocessing == "vncorenlp":
        setup()
    rows, m = load()
    texts, pre_id = prepare(rows, m["files"][0]["sha256"], args.preprocessing)
    protocol = {
        "dataset_sha256": m["files"][0]["sha256"],
        "preprocessing": args.preprocessing,
        "preprocessing_sha256": pre_id,
        "seed": 42,
    }
    config = {
        **DEFAULT,
        "epochs": args.epochs,
        "batch_size": args.batch_size,
        "learning_rate": args.learning_rate,
        "preprocessing": args.preprocessing,
    }
    target = Path("experiments/vlsp2018_absa/frozen/experiment_config.json")
    definition = {"phobert": config, "protocol": protocol}
    if target.exists() and json.loads(target.read_text(encoding="utf-8")) != definition:
        raise ValueError("Frozen experiment config differs; use an explicitly named new protocol")
    save(target, definition)
    # JSON is also valid YAML; keep the requested YAML filename without a second parser dependency.
    save(
        "experiments/vlsp2018_absa/frozen/experiment_config.yaml",
        {"phobert": config, "protocol": protocol},
    )
    artifact, result = train(rows, texts, protocol, config, device=args.device, resume=args.resume)
    print(json.dumps(result), flush=True)


if __name__ == "__main__":
    main()
