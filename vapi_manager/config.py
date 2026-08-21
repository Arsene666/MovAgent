"""
config.py — Variables de configuration du vapi_manager
========================================================
Toutes les variables lues depuis le .env.
"""

import os
from dotenv import load_dotenv

load_dotenv(os.path.join(os.path.dirname(__file__), "..", ".env"))

# ── Clés API ──
VAPI_API_KEY          = os.getenv("VAPI_API_KEY", "")
TEMPLATE_ASSISTANT_ID = os.getenv("TEMPLATE_ASSISTANT_ID", "")
TWILIO_ACCOUNT_SID    = os.getenv("TWILIO_ACCOUNT_SID", "")
TWILIO_AUTH_TOKEN     = os.getenv("TWILIO_AUTH_TOKEN", "")
MOVALIB_API_KEY       = os.getenv("MOVALIB_API_KEY", "")

# ── URLs ──
VAPI_BASE_URL = "https://api.vapi.ai"
SERVER_URL    = os.getenv("SERVER_URL", "")

# ── Préfixe des assistants gérés ──
MOVALIB_PREFIX = "MovAgent"

# ── Période d'abonnement par défaut ──
DUREE_PERIODE_JOURS = 14
CREDITS_DEFAUT      = 20

# ── Fichiers ──
PROMPTS_DIR        = os.path.join(os.path.dirname(__file__), "..", "prompts")
SYSTEM_PROMPT_FILE = os.path.join(PROMPTS_DIR, "system_prompt.md")
FIRST_MESSAGE_FILE = os.path.join(PROMPTS_DIR, "first_message.txt")
GARAGES_FILE       = os.path.join(os.path.dirname(__file__), "..", "garages.json")


def load_default_prompt() -> str:
    with open(SYSTEM_PROMPT_FILE, "r", encoding="utf-8") as f:
        return f.read()


def load_default_first_message() -> str:
    with open(FIRST_MESSAGE_FILE, "r", encoding="utf-8") as f:
        return f.read()