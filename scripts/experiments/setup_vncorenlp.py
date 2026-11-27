import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from src.experiments.phobert.preprocess import setup

if __name__ == "__main__":
    print(json.dumps(setup(), ensure_ascii=True, indent=2))
