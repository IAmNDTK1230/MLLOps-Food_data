import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from src.experiments.absa.data import freeze

if __name__ == "__main__":
    rows, manifest = freeze()
    print("Verified original memberships:", manifest["split_counts"])
    print("Dataset SHA256:", manifest["files"][0]["sha256"])
