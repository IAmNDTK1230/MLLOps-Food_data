import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import json

from scripts.run_paired_import import (
    ROOT as ROOT,  # Compatibility export; preserve the original module namespace.
)
from src.canonical.index_sync import sync_lexical

if __name__ == "__main__":
    print(json.dumps(sync_lexical()))
