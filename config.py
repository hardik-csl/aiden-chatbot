import os
from pathlib import Path

try:
    from dotenv import load_dotenv
except ImportError:  # pragma: no cover - optional dependency in some environments
    def load_dotenv(*_args, **_kwargs):
        return False


ROOT_DIR = Path(__file__).resolve().parent
ENV_PATH = ROOT_DIR / "mentor_brain" / ".env"
load_dotenv(ENV_PATH)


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


def get_openai_settings():
    """Return OpenAI settings from the environment."""
    return {
        "api_key": os.environ.get("OPENAI_API_KEY"),
        "model": os.environ.get("OPENAI_MODEL", "gpt-4o-mini"),
    }


def get_gemini_settings():
    """Return Gemini settings from the environment."""
    return {
        "api_key": os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY"),
        "model": os.environ.get("GEMINI_MODEL", "gemini-2.5-flash"),
    }
