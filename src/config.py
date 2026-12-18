import os
from pathlib import Path

from dotenv import load_dotenv
from loguru import logger

# ==========================================
# PROJECT PATHS
# ==========================================

ROOT = Path(__file__).resolve().parents[1]
load_dotenv(ROOT / ".env")

DATA_DIR = ROOT / "data"
DOCS_DIR = DATA_DIR / "documents"  # generated PDFs (the "uploads")
TRUTH_DIR = DATA_DIR / "ground_truth"  # the correct answer for every document
EXTRACTED_DIR = DATA_DIR / "extracted"  # what Claude extracted
MANIFEST = DATA_DIR / "manifest.json"  # one entry per applicant
LOG_DIR = ROOT / "logs"

for directory in [DATA_DIR, DOCS_DIR, TRUTH_DIR, EXTRACTED_DIR, LOG_DIR]:
    directory.mkdir(parents=True, exist_ok=True)


# ==========================================
# LOGGING
# ==========================================

logger.remove()
logger.add(
    lambda m: print(m, end=""), level=os.getenv("LOG_LEVEL", "INFO"), colorize=True
)
logger.add(LOG_DIR / "app.log", rotation="10 MB", retention="7 days", level="DEBUG")

# ==========================================
# CLAUDE
# ==========================================

ANTHROPIC_API_KEY = os.getenv("ANTHROPIC_API_KEY", "")
if not ANTHROPIC_API_KEY:
    raise ValueError("ANTHROPIC_API_KEY is empty")

CLAUDE_MODEL = os.getenv("CLAUDE_MODEL", "claude-sonnet-5-5")
MAX_OUTPUT_TOKENS = int(
    os.getenv("MAX_OUTPUT_TOKENS", "4096")
)  # statements have many lines


# ==========================================
# SYNTHETIC DATA
# ==========================================

SEED = int(os.getenv("SEED", "42"))  # same seed → same documents
TAMPER_RATE = float(
    os.getenv("TAMPER_RATE", "0.2")
)  # share of applicants with a doctored payslip


# ==========================================
# VERIFICATION (Phase 2)
# ==========================================

from datetime import date as _date  # noqa: E402

VERIFIED_DIR = DATA_DIR / "verification"
VERIFIED_DIR.mkdir(parents=True, exist_ok=True)
FILE_IDS = (
    DATA_DIR / "file_ids.json"
)  # local map: PDF → Files API id (never trust ids from users)

USE_FILES_API = os.getenv("USE_FILES_API", "true").lower() == "true"
APPLICATION_DATE = _date.fromisoformat(os.getenv("APPLICATION_DATE", "2026-12-01"))
MAX_DOC_AGE_DAYS = int(os.getenv("MAX_DOC_AGE_DAYS", "90"))  # Fynbos KYC policy
AMOUNT_TOLERANCE = float(os.getenv("AMOUNT_TOLERANCE", "1.00"))  # rand; rounding slack


# ==========================================
# EVALUATION + SCALE (Phase 3)
# ==========================================

SCANNED_DIR = (
    DATA_DIR / "documents_scanned"
)  # phone-photo versions of the same documents
RUNS_DIR = DATA_DIR / "runs"  # one folder per extraction run (model × set × mode)
EVAL_DIR = DATA_DIR / "eval"
for directory in [SCANNED_DIR, RUNS_DIR, EVAL_DIR]:
    directory.mkdir(parents=True, exist_ok=True)

MODELS = {"sonnet": "claude-sonnet-5-5", "haiku": "claude-haiku-5-5"}

# USD per million tokens, STANDARD (non-batch) prices. Batch = 50% of these.
# Check https://platform.claude.com/docs/en/about-claude/pricing before quoting numbers.
PRICES = {
    "claude-sonnet-5-5": {"input": 2.00, "output": 10.00},
    "claude-haiku-5-5": {"input": 0.10, "output": 0.50},
}
BATCH_DISCOUNT = 0.5
