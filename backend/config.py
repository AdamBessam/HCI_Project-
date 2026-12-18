"""Settings, read from environment variables (and from an optional `.env` file at the repo root).

Real environment variables always win over values in `.env`.
The OpenAI API key is NOT a setting: it is never read from `.env` (see backend/llm.py and run.py).
"""

import math
import os
import re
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

# Multiplies every time limit. A pilot can also use the full duration (1.0).
TIME_SCALE = float(os.environ.get("TIME_SCALE", "1.0"))
if not math.isfinite(TIME_SCALE) or TIME_SCALE <= 0:
    raise ValueError("TIME_SCALE must be a positive finite number.")

PAPER_PROTOCOL = "paper-aligned-v1"
MCQ_PROTOCOL = "dual-domain-mcq-v1"
# 17 Dec 2026: visual lessons, count prediction and structured explanations (compression and transmissions).
INTERACTIVE_PROTOCOL = "interactive-mcq-v2"
# 17 Dec 2026: image-processing and topography with shared visual renderers and rules-only reference drawer.
VISUAL_PROTOCOL = "visual-mcq-v3"
INTERACTIVE_PROTOCOLS = frozenset({INTERACTIVE_PROTOCOL, VISUAL_PROTOCOL})
MCQ_PROTOCOLS = frozenset({MCQ_PROTOCOL, INTERACTIVE_PROTOCOL, VISUAL_PROTOCOL})
# The default stays the validated protocol. v2 and v3 are opt-in (STUDY_PROTOCOL=... with STUDY_CONTENT_DIR)
# until their topics are approved: their banks are not in the repository.
PROTOCOL_VERSION = os.environ.get("STUDY_PROTOCOL", MCQ_PROTOCOL)
if PROTOCOL_VERSION not in {PAPER_PROTOCOL, *MCQ_PROTOCOLS}:
    raise ValueError(f"Unknown study protocol: {PROTOCOL_VERSION}")
INTERACTIVE = PROTOCOL_VERSION in INTERACTIVE_PROTOCOLS
VISUAL = PROTOCOL_VERSION == VISUAL_PROTOCOL
STUDY_CONTENT_DIR = Path(os.environ.get(
    "STUDY_CONTENT_DIR", CONTENT_DIR / ("visual" if VISUAL else "interactive" if INTERACTIVE else "dual-domain")))
STUDY_TEXTS_PATH = CONTENT_DIR / (
    "visual-texts.json" if VISUAL else "interactive-texts.json" if INTERACTIVE else "dual-domain-texts.json"
)
ALLOCATION_SEED = int(os.environ["ALLOCATION_SEED"]) if "ALLOCATION_SEED" in os.environ else None
SYNTHETIC_CONTENT = _flag("STUDY_SYNTHETIC", "false")

# The subprocess mode is for tests and trusted local examples only.
CODE_RUNNER = os.environ.get("CODE_RUNNER", "docker")
if CODE_RUNNER not in {"docker", "local"}:
    raise ValueError("CODE_RUNNER must be 'docker' or 'local'.")
CODE_RUNNER_IMAGE = os.environ.get(
    "CODE_RUNNER_IMAGE", "python@sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016"
)
if CODE_RUNNER == "docker" and not re.fullmatch(r"[^\s@]+@sha256:[0-9a-f]{64}", CODE_RUNNER_IMAGE):
    raise ValueError("CODE_RUNNER_IMAGE must be pinned by its sha256 digest.")
APP_BUILD_COMMIT = os.environ.get("APP_BUILD_COMMIT")
if APP_BUILD_COMMIT is not None and not re.fullmatch(r"[0-9a-f]{40}", APP_BUILD_COMMIT):
    raise ValueError("APP_BUILD_COMMIT must be a full Git commit SHA.")

# SQLite file. A relative path is relative to the repo root.
DB_PATH = Path(os.environ.get("DB_PATH", f"data/{PROTOCOL_VERSION}.db"))
if not DB_PATH.is_absolute():
    DB_PATH = ROOT / DB_PATH

# Experimenter page from other computers on the network. false = only from this laptop (localhost).
ALLOW_REMOTE_ADMIN = _flag("ALLOW_REMOTE_ADMIN", "false")

# --- Screenshot and copy protection (SPEC §4.1) ---
# The experimenter page flags a session when the participant was away from the window for longer than this during
# one post-test problem (seconds, x TIME_SCALE like the post-test itself).
INTEGRITY_AWAY_LIMIT_S = float(os.environ.get("INTEGRITY_AWAY_LIMIT_S", "20"))

# Which tutor conditions wait 30 s between two hint reveals (R01). One of:
#   "system"          only the system-controlled tutor waits (amendment of 13 Dec 2026)
#   "system,learner"  both progressive tutors wait the same (equal pacing; the first pilots)
#   "none"            no wait anywhere (paper §2.6)
HINT_COOLDOWN_CHOICES = {"system": ("system",), "system,learner": ("system", "learner"), "none": ()}
_cooldown = os.environ.get("HINT_COOLDOWN_CONDITIONS", "system").strip().lower().replace(" ", "")
if _cooldown not in HINT_COOLDOWN_CHOICES:
    raise SystemExit(f"HINT_COOLDOWN_CONDITIONS must be one of {sorted(HINT_COOLDOWN_CHOICES)}, not {_cooldown!r}")
HINT_COOLDOWN_CONDITIONS = HINT_COOLDOWN_CHOICES[_cooldown]
# How long those tutors wait between two hint reveals, in seconds before TIME_SCALE (decision R01). Whole seconds,
# 5 to 60: three waits must fit in a 240 s training problem, or level 4 can be out of reach.
_cooldown_s = os.environ.get("HINT_COOLDOWN_SECONDS", "30").strip()
if not _cooldown_s.isdigit() or not 5 <= int(_cooldown_s) <= 60:
    raise SystemExit(f"HINT_COOLDOWN_SECONDS must be a whole number from 5 to 60, not {_cooldown_s!r}")
HINT_COOLDOWN_SECONDS = int(_cooldown_s)

# --- Historical chatbot module (inactive in the experiment) ---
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
