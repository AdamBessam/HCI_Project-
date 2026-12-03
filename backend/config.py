"""Settings, read from environment variables (and from an optional `.env` file at the repo root).

Real environment variables always win over values in `.env`.
"""

import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CONTENT_DIR = ROOT / "content"


def _load_env_file(path: Path) -> None:
    """Copy KEY=VALUE lines from `path` into os.environ, without overwriting existing variables."""
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip())


_load_env_file(ROOT / ".env")

# PIN for the experimenter page (/admin). Change it in .env on the study laptop.
ADMIN_PIN = os.environ.get("ADMIN_PIN", "1234")

# Multiplies every time limit. 1.0 = real study, 0.1 = timers 10x shorter (pilots, tests).
TIME_SCALE = float(os.environ.get("TIME_SCALE", "1.0"))

# Show the manipulation check question after each block (SPEC §9). When false, manip_check is empty in exports.
ASK_MANIP_CHECK = os.environ.get("ASK_MANIP_CHECK", "true").strip().lower() in ("true", "1", "yes")

# SQLite file. A relative path is relative to the repo root.
DB_PATH = Path(os.environ.get("DB_PATH", "data/study.db"))
if not DB_PATH.is_absolute():
    DB_PATH = ROOT / DB_PATH
