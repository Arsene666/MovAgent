"""
config.py — Configuration et templates par défaut
==================================================
Contient toutes les variables d'environnement et les templates
de prompt/first message utilisés lors de la création d'un assistant.

{garage_name} est la variable remplacée par le vrai nom du garage
avant chaque envoi vers l'API Vapi.
"""

import os
from dotenv import load_dotenv

load_dotenv()

# ── Clés API ──
VAPI_API_KEY          = os.getenv("VAPI_API_KEY", "")
TEMPLATE_ASSISTANT_ID = os.getenv("TEMPLATE_ASSISTANT_ID", "")
TWILIO_ACCOUNT_SID    = os.getenv("TWILIO_ACCOUNT_SID", "")
TWILIO_AUTH_TOKEN     = os.getenv("TWILIO_AUTH_TOKEN", "")
MOVALIB_API_KEY       = os.getenv("MOVALIB_API_KEY", "")

# ── URLs ──
VAPI_BASE_URL = "https://api.vapi.ai"

# ── Préfixe des assistants Movalib ──
MOVALIB_PREFIX = "MovAgent"

# ── Chemin des fichiers de prompt ──
# Ces fichiers sont la source de vérité pour le prompt et le first message.
# Pour modifier le prompt → éditer prompts/system_prompt.md
# Pour modifier le first message → éditer prompts/first_message.txt
PROMPTS_DIR          = os.path.join(os.path.dirname(__file__), "..", "prompts")
SYSTEM_PROMPT_FILE   = os.path.join(PROMPTS_DIR, "system_prompt.md")
FIRST_MESSAGE_FILE   = os.path.join(PROMPTS_DIR, "first_message.txt")

# ── Chemin du fichier garages ──
GARAGES_FILE = os.path.join(os.path.dirname(__file__), "..", "garages.json")


def load_default_prompt() -> str:
    """Charge le system prompt depuis prompts/system_prompt.md."""
    with open(SYSTEM_PROMPT_FILE, "r", encoding="utf-8") as f:
        return f.read()


def load_default_first_message() -> str:
    """Charge le first message depuis prompts/first_message.txt."""
    with open(FIRST_MESSAGE_FILE, "r", encoding="utf-8") as f:
        return f.read()