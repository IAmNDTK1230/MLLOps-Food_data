"""Campaign-local immutable identities and secret-free metrics; no production writes."""

import csv
import hashlib
import importlib.metadata
import json
import os
import platform
import sys
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CAMPAIGN = "defense_20261124_v1"
RUNS = ROOT / "experiments/runs" / CAMPAIGN


def sha(path):
    h = hashlib.sha256()
    with Path(path).open("rb") as f:
        for block in iter(lambda: f.read(8 * 1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def identity(obj):
    return hashlib.sha256(
        json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()


def write(path, obj, immutable=False):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    body = json.dumps(obj, ensure_ascii=False, indent=2, default=str) + "\n"
    if immutable and path.exists():
        if path.read_text(encoding="utf-8") != body:
            raise ValueError("Immutable artifact already exists: " + str(path))
        return
    temp = path.with_suffix(path.suffix + ".tmp")
    temp.write_text(body, encoding="utf-8")
    os.replace(temp, path)


def csv_write(path, records):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    if not records:
        return
    keys = list(dict.fromkeys(k for row in records for k in row))
    with path.open("w", newline="", encoding="utf-8") as f:
        out = csv.DictWriter(f, fieldnames=keys)
        out.writeheader()
        out.writerows(records)


def versions():
    result = {}
    for name in [
        "torch",
        "transformers",
        "scikit-learn",
        "numpy",
        "pandas",
        "wandb",
        "peft",
        "bitsandbytes",
        "trl",
        "datasets",
        "pyarrow",
        "py_vncorenlp",
    ]:
        try:
            result[name] = importlib.metadata.version(name)
        except importlib.metadata.PackageNotFoundError:
            result[name] = None
    result["torch_distribution_metadata"] = result.get("torch")
    runtime = sys.modules.get("torch")
    result["torch"] = getattr(runtime, "__version__", None)
    result["torch_runtime_version_status"] = (
        "loaded module" if runtime else "not imported; distribution metadata is not runtime proof"
    )
    return result


def run_start(group, config, protocol):
    key = identity([group, config, protocol])[:16]
    folder = RUNS / (group + "_" + key)
    if (folder / "final_manifest.json").exists():
        return folder, True
    folder.mkdir(parents=True, exist_ok=True)
    initial = folder / "initial_manifest.json"
    if not initial.exists():
        write(
            initial,
            {
                "run_id": folder.name,
                "group": group,
                "campaign": CAMPAIGN,
                "timestamp_utc": datetime.now(UTC).isoformat(),
                "git_commit": None,
                "dirty_tree_status": "UNKNOWN_NO_GIT_DIRECTORY",
                "config": config,
                "protocol": protocol,
                "python": platform.python_version(),
                "platform": platform.platform(),
                "software": versions(),
                "code_provenance_note": "Expanded runner hashes introduced during campaign; older initial manifests only hashed utilities/scorer; no Git commit is invented",
                "code_hashes": {
                    str(p.relative_to(ROOT)): sha(p)
                    for p in sorted(
                        set(
                            [
                                Path(__file__),
                                ROOT / "src/experiments/absa/metrics.py",
                                ROOT / "src/experiments/absa/data.py",
                                ROOT / "src/experiments/phobert/train.py",
                                ROOT / "src/experiments/phobert/model.py",
                            ]
                            + list((ROOT / "experiments/scripts").glob("*.py"))
                        )
                    )
                    if p.is_file()
                },
            },
            immutable=True,
        )
    return folder, False


def metric(folder, values, step=None):
    record = {"timestamp_utc": datetime.now(UTC).isoformat(), "step": step, **values}
    with (Path(folder) / "metrics.jsonl").open("a", encoding="utf-8") as f:
        f.write(json.dumps(record, ensure_ascii=False, default=str) + "\n")


def finish(folder, results, artifacts=None, status="COMPLETED"):
    rows = {str(Path(p).relative_to(ROOT)): sha(p) for p in (artifacts or []) if Path(p).is_file()}
    write(
        Path(folder) / "final_manifest.json",
        {
            "run_id": Path(folder).name,
            "status": status,
            "finished_utc": datetime.now(UTC).isoformat(),
            "results": results,
            "artifacts": rows,
        },
        immutable=True,
    )


def data():
    from src.experiments.absa.data import load

    rows, manifest = load()
    cache = ROOT / "data/experiments/vlsp2018_restaurant/preprocessed_be161b6f4f895b0c.json"
    texts = json.loads(cache.read_text(encoding="utf-8"))
    assert all(len(texts[s]) == len(rows[s]) for s in rows)
    train_text = {r["text"] for r in rows["train"]}
    clean = [i for i, r in enumerate(rows["dev"]) if r["text"] not in train_text]
    protocol = {
        "dataset": "VLSP2018 Restaurant, pinned mirror verified against original project",
        "dataset_sha256": manifest["files"][0]["sha256"],
        "original_split_manifest_sha256": sha(
            ROOT / "experiments/vlsp2018_absa/frozen/split_manifest.json"
        ),
        "segmentation": "cached VnCoreNLP 1.2; no raw fallback",
        "segmentation_sha256": sha(cache),
        "train_membership_sha256": identity([r["text"] for r in rows["train"]]),
        "dev_selection_membership_sha256": identity(clean),
        "test_membership_sha256": identity([r["text"] for r in rows["test"]]),
        "dev_selection_rule": "Original DEV membership minus exact TRAIN-text duplicates; official splits themselves unchanged",
        "dev_selection_rows": len(clean),
        "test_selection_used": False,
    }
    return rows, texts, clean, protocol


def bootstrap_pair_ci(gold, pred, seed=20261124, repetitions=2000):
    import numpy as np

    gold = np.asarray(gold)
    pred = np.asarray(pred)
    tp = ((gold == pred) & (gold > 0)).sum(1)
    fp = ((pred > 0) & (pred != gold)).sum(1)
    fn = ((gold > 0) & (pred != gold)).sum(1)
    rng = np.random.default_rng(seed)
    scores = []
    for _ in range(repetitions):
        ix = rng.integers(0, len(gold), len(gold))
        den = 2 * tp[ix].sum() + fp[ix].sum() + fn[ix].sum()
        scores.append(float(2 * tp[ix].sum() / den) if den else 0.0)
    return {
        "method": "paired row bootstrap, percentile interval",
        "repetitions": repetitions,
        "n": len(gold),
        "low": float(np.percentile(scores, 2.5)),
        "high": float(np.percentile(scores, 97.5)),
        "seed": seed,
    }
