import os
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent
DEFAULT_GEMINI_MODEL = "gemini-3.5-flash"
DEPRECATED_GEMINI_MODELS = {
    "gemini-2.0-flash",
    "gemini-2.0-flash-001",
    "gemini-2.0-flash-lite",
    "gemini-2.0-flash-lite-001",
    "gemini-2.5-flash",
    "gemini-2.5-flash-preview-05-20",
    "gemini-2.5-flash-preview-09-25",
    "gemini-2.5-flash-lite-preview-09-2025",
    "gemini-2.5-flash-lite",
}


def _load_env_file(path: Path, *, override: bool = False) -> None:
    """Load a simple KEY=VALUE env file without requiring python-dotenv."""
    if not path.exists():
        return

    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip("'").strip('"')
        if not key:
            continue
        if override or not os.environ.get(key):
            os.environ[key] = value


def load_project_env() -> None:
    """Load repo-local env files in a deterministic order."""
    _load_env_file(ROOT_DIR / "mentor_brain" / ".env", override=False)
    _load_env_file(ROOT_DIR / "csl_aiden_voice" / ".env", override=False)


load_project_env()


def get_odoo_connection_settings():
    """Return the Odoo XML-RPC settings with safe defaults."""
    return {
        "url": os.environ.get("ODOO_URL", "https://cslforce.com/"),
        "db": os.environ.get("ODOO_DB", "cslforce_live"),
        "user": os.environ.get("ODOO_USER", "ram@cloudsciencelabs.com"),
        "password": os.environ.get("ODOO_PASS", "Secure@089"),
    }


def get_livekit_settings():
    """Return LiveKit settings from the environment."""
    return {
        "api_key": os.environ.get("LIVEKIT_API_KEY"),
        "api_secret": os.environ.get("LIVEKIT_API_SECRET"),
        "url": os.environ.get("LIVEKIT_URL"),
    }


def get_gemini_settings():
    """Return Gemini settings from the environment."""
    model = os.environ.get("GEMINI_MODEL", DEFAULT_GEMINI_MODEL)
    return {
        "api_key": os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY"),
        "model": normalize_gemini_model(model),
    }


def get_groq_settings():
    """Return Groq settings from the environment."""
    return {
        "api_key": os.environ.get("GROQ_API_KEY"),
        "model": os.environ.get("GROQ_MODEL", "llama-3.3-70b-versatile"),
    }


def normalize_gemini_model(model: str | None) -> str:
    """Map deprecated Gemini model names to the current stable default."""
    if not model:
        return DEFAULT_GEMINI_MODEL
    normalized = str(model).strip()
    if normalized in DEPRECATED_GEMINI_MODELS:
        return DEFAULT_GEMINI_MODEL
    return normalized
