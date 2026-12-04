"""Settings, read from environment variables (and from an optional `.env` file at the repo root).

Real environment variables always win over values in `.env`.
The OpenAI API key is NOT a setting: it is never read from `.env` (see backend/llm.py and run.py).
"""

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CONTENT_DIR = ROOT / "content"

SECRET_KEYS = {"LLM_API_KEY"}  # never taken from a file (SPEC §6.2.5)


def _load_env_file(path: Path) -> None:
    """Copy KEY=VALUE lines from `path` into os.environ, without overwriting existing variables."""
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        if key.strip() in SECRET_KEYS:
            print(f"Ignored {key.strip()} in {path.name}: the API key must never be stored in a file.", file=sys.stderr)
            continue
        os.environ.setdefault(key.strip(), value.strip())


def _flag(name: str, default: str) -> bool:
    return os.environ.get(name, default).strip().lower() in ("true", "1", "yes")


_load_env_file(ROOT / ".env")

# PIN for the experimenter page (/admin). Change it in .env on the study laptop.
ADMIN_PIN = os.environ.get("ADMIN_PIN", "1234")

# Multiplies every time limit. 1.0 = real study, 0.1 = timers 10x shorter (pilots, tests).
TIME_SCALE = float(os.environ.get("TIME_SCALE", "1.0"))

# Show the manipulation check question after each block (SPEC §9). When false, manip_check is empty in exports.
ASK_MANIP_CHECK = _flag("ASK_MANIP_CHECK", "true")

# SQLite file. A relative path is relative to the repo root.
DB_PATH = Path(os.environ.get("DB_PATH", "data/study.db"))
if not DB_PATH.is_absolute():
    DB_PATH = ROOT / DB_PATH

# Experimenter page from other computers on the network. false = only from this laptop (localhost).
ALLOW_REMOTE_ADMIN = _flag("ALLOW_REMOTE_ADMIN", "false")

# --- System-controlled tutor: try each hint before the next one (SPEC §6.1.1) ---
# After hint levels 1-3 the button stays locked for this long (x TIME_SCALE, like every timer), unless the
# participant tries the hint first: changes a blank and clicks Run (or only changes a blank if REQUIRES_RUN is false).
HINT_UNLOCK_SECONDS = float(os.environ.get("HINT_UNLOCK_SECONDS", "30"))
HINT_UNLOCK_REQUIRES_RUN = _flag("HINT_UNLOCK_REQUIRES_RUN", "true")

# --- Screenshot and copy protection (SPEC §4.1) ---
# The experimenter page flags a session when the participant was away from the window for longer than this during
# one post-test problem (seconds, x TIME_SCALE like the post-test itself).
INTEGRITY_AWAY_LIMIT_S = float(os.environ.get("INTEGRITY_AWAY_LIMIT_S", "20"))

# --- Version 1 chatbot (SPEC §6.2) ---
LLM_PROVIDER = os.environ.get("LLM_PROVIDER", "openai_compatible")  # or "fake": canned replies, no network
LLM_BASE_URL = os.environ.get("LLM_BASE_URL", "https://api.openai.com/v1")
LLM_MODEL = os.environ.get("LLM_MODEL", "gpt-4o-mini")
LLM_TEMPERATURE = float(os.environ.get("LLM_TEMPERATURE", "0"))
LLM_SEED = int(os.environ.get("LLM_SEED", "42"))
LLM_MAX_TOKENS = int(os.environ.get("LLM_MAX_TOKENS", "700"))  # longest reply
LLM_TIMEOUT_S = float(os.environ.get("LLM_TIMEOUT_S", "60"))
LLM_PRICE_INPUT_PER_M = float(os.environ.get("LLM_PRICE_INPUT_PER_M", "0.15"))  # USD per million tokens
LLM_PRICE_OUTPUT_PER_M = float(os.environ.get("LLM_PRICE_OUTPUT_PER_M", "0.60"))
LLM_MAX_MESSAGES_PER_STUDENT = int(os.environ.get("LLM_MAX_MESSAGES_PER_STUDENT", "10"))  # per participant
