"""Host CLI for canonical paired import; only reads this project's demo env."""

import os
import sys
from pathlib import Path
from urllib.parse import quote

ROOT = Path(__file__).resolve().parents[1]
os.chdir(ROOT)
sys.path.insert(0, str(ROOT))
if os.name == "nt" and not os.getenv("FOODY_DATABASE_URL"):
    settings = dict(
        line.split("=", 1)
        for line in (ROOT / ".env.demo").read_text(encoding="utf-8-sig").splitlines()
        if "=" in line and not line.startswith("#")
    )
    assert settings["COMPOSE_PROJECT_NAME"] == "foody-full-demo"
    os.environ["FOODY_DATABASE_URL"] = (
        "postgresql://foody:"
        + quote(settings["FOODY_DB_PASSWORD"], safe="")
        + "@127.0.0.1:5433/foody"
    )
if __name__ == "__main__":
    from src.canonical.paired_import import main

    main()
