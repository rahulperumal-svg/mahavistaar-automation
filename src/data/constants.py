"""Runtime configuration for MahaVistaar automation."""
import os
from dotenv import load_dotenv

load_dotenv()

CHAT_URL = os.getenv("CHAT_URL", "https://prodaskvistaar.mahapocra.gov.in/chat")
CHAT_TOKEN = os.getenv("CHAT_TOKEN", "")
RESPONSE_TIMEOUT_MS = int(os.getenv("RESPONSE_TIMEOUT_MS", "60000"))
HEADLESS = os.getenv("HEADLESS", "false").lower() in {"1", "true", "yes"}


def authenticated_chat_url() -> str:
    """Build the URL at runtime without persisting the token in source code."""
    if not CHAT_TOKEN:
        return CHAT_URL
    sep = "&" if "?" in CHAT_URL else "?"
    return f"{CHAT_URL}{sep}token={CHAT_TOKEN}"
