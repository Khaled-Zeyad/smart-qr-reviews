import os
from pathlib import Path
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")

DATA_DIR = Path(os.getenv("DATA_DIR") or ROOT / "data")
LOGO_DIR = DATA_DIR / "logos"
DB_PATH = DATA_DIR / "app.db"
DATA_DIR.mkdir(parents=True, exist_ok=True)
LOGO_DIR.mkdir(parents=True, exist_ok=True)

BASE_URL = os.getenv("BASE_URL", "http://localhost:8000").rstrip("/")
ADMIN_PASSWORD = os.getenv("ADMIN_PASSWORD", "")
SECRET_KEY = os.getenv("SECRET_KEY", "")

# Provider fallback order: Gemini, Groq, OpenRouter. Empty keys are skipped; no keys = local templates.
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "").strip()
GEMINI_MODEL = os.getenv("GEMINI_MODEL") or "gemini-3.5-flash-lite"
GROQ_API_KEY = os.getenv("GROQ_API_KEY", "").strip()
GROQ_MODEL = os.getenv("GROQ_MODEL") or "openai/gpt-oss-120b"
OPENROUTER_API_KEY = os.getenv("OPENROUTER_API_KEY", "").strip()
OPENROUTER_MODEL = os.getenv("OPENROUTER_MODEL") or "google/gemini-3.5-flash-lite"

AI_CHAIN = [n for n, k in (("gemini", GEMINI_API_KEY), ("groq", GROQ_API_KEY), ("openrouter", OPENROUTER_API_KEY)) if k]

ARABIC_FONT = os.getenv("ARABIC_FONT_PATH", "")
ARABIC_FONT_BOLD = os.getenv("ARABIC_FONT_BOLD_PATH", "")

if len(ADMIN_PASSWORD) < 8 or ADMIN_PASSWORD == "change-me-please":
    raise SystemExit("ADMIN_PASSWORD in .env must be at least 8 characters and not the default value.")
if len(SECRET_KEY) < 16:
    raise SystemExit("SECRET_KEY in .env must be at least 16 characters (start.sh generates it).")
