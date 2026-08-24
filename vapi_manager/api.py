"""
api.py — Appels HTTP vers Vapi
==============================
Toutes les fonctions qui communiquent avec l'API Vapi.
Si l'API change, c'est uniquement ici qu'on corrige.
"""

import httpx
from vapi_manager.config import (
    VAPI_API_KEY,
    VAPI_BASE_URL,
    MOVALIB_PREFIX,
)


# ══════════════════════════════════════════════════════
# HEADERS
# ══════════════════════════════════════════════════════

def vapi_headers() -> dict:
    return {
        "Authorization": f"Bearer {VAPI_API_KEY}",
        "Content-Type": "application/json",
    }


# ══════════════════════════════════════════════════════
# VAPI — ASSISTANTS
# ══════════════════════════════════════════════════════

def get_all_assistants() -> list:
    """Récupère tous les assistants du compte Vapi."""
    with httpx.Client(timeout=30) as c:
        r = c.get(f"{VAPI_BASE_URL}/assistant", headers=vapi_headers())
        r.raise_for_status()
        return r.json()


def get_movalib_assistants() -> list:
    """Récupère tous les aasistants."""
    return [
        a for a in get_all_assistants()
    ]


def get_assistant(assistant_id: str) -> dict:
    """Récupère un assistant par son ID."""
    with httpx.Client(timeout=30) as c:
        r = c.get(f"{VAPI_BASE_URL}/assistant/{assistant_id}", headers=vapi_headers())
        r.raise_for_status()
        return r.json()


def create_assistant(payload: dict) -> dict:
    """Crée un nouvel assistant."""
    with httpx.Client(timeout=30) as c:
        r = c.post(f"{VAPI_BASE_URL}/assistant", headers=vapi_headers(), json=payload)
        r.raise_for_status()
        return r.json()


def update_assistant(assistant_id: str, payload: dict) -> dict:
    """Met à jour partiellement un assistant (PATCH)."""
    with httpx.Client(timeout=30) as c:
        r = c.patch(
            f"{VAPI_BASE_URL}/assistant/{assistant_id}",
            headers=vapi_headers(),
            json=payload,
        )
        r.raise_for_status()
        return r.json()


def delete_assistant(assistant_id: str) -> None:
    """Supprime définitivement un assistant."""
    with httpx.Client(timeout=30) as c:
        r = c.delete(f"{VAPI_BASE_URL}/assistant/{assistant_id}", headers=vapi_headers())
        r.raise_for_status()


# ══════════════════════════════════════════════════════
# VAPI — NUMÉROS DE TÉLÉPHONE
# ══════════════════════════════════════════════════════

def import_twilio_number(
    twilio_number: str,
    twilio_account_sid: str,
    twilio_auth_token: str,
    label: str = "",
) -> dict:
    """
    Importe un numéro Twilio existant dans Vapi.
    Le numéro doit déjà exister dans le compte Twilio.

    Paramètres :
        twilio_number      : numéro au format E.164 (+33XXXXXXXXX)
        twilio_account_sid : Account SID Twilio
        twilio_auth_token  : Auth Token Twilio
        label              : nom affiché dans Vapi (ex: "Garage Martin")
    """
    payload = {
        "provider": "twilio",
        "number": twilio_number,
        "twilioAccountSid": twilio_account_sid,
        "twilioAuthToken": twilio_auth_token,
        "smsEnabled": False,
    }
    if label:
        payload["name"] = label

    with httpx.Client(timeout=30) as c:
        r = c.post(
            f"{VAPI_BASE_URL}/phone-number",
            headers=vapi_headers(),
            json=payload,
        )
        r.raise_for_status()
        return r.json()


def assign_assistant_to_number(phone_number_id: str, assistant_id: str) -> dict:
    """
    Assigne un assistant à un numéro de téléphone Vapi.
    Après cette opération, les appels entrants sur ce numéro
    seront gérés par l'assistant spécifié.
    """
    with httpx.Client(timeout=30) as c:
        r = c.patch(
            f"{VAPI_BASE_URL}/phone-number/{phone_number_id}",
            headers=vapi_headers(),
            json={"assistantId": assistant_id},
        )
        r.raise_for_status()
        return r.json()


def update_assistant_phone_number(phone_number_id: str, assistant_id) -> dict:
    """
    Assigne ou dissocie un assistant d'un numéro de téléphone Vapi.
    Passer assistant_id=None pour dissocier.
    """
    with httpx.Client(timeout=30) as c:
        r = c.patch(
            f"{VAPI_BASE_URL}/phone-number/{phone_number_id}",
            headers=vapi_headers(),
            json={"assistantId": assistant_id},
        )
        r.raise_for_status()
        return r.json()


def get_all_phone_numbers() -> list:
    """Récupère tous les numéros de téléphone du compte Vapi."""
    with httpx.Client(timeout=30) as c:
        r = c.get(f"{VAPI_BASE_URL}/phone-number", headers=vapi_headers())
        r.raise_for_status()
        return r.json()

def delete_phone_number(phone_number_id: str) -> list:
    """Supprime définitivement un numéro de téléphone."""
    with httpx.Client(timeout=30) as c:
        r = c.delete(f"{VAPI_BASE_URL}/phone-number/{phone_number_id}", headers=vapi_headers())
        r.raise_for_status()

def update_keyterms(assistant_id: str, keyterms: list) -> dict:
    """
    Met à jour les keyterms du transcriber Deepgram Nova-3.
    Nova-3 utilise le champ 'keyterm' qui supporte les mots simples ET les phrases.
    Format : liste de strings simples (pas d'intensificateur).
    """
    with httpx.Client(timeout=30) as c:
        r = c.get(
            f"{VAPI_BASE_URL}/assistant/{assistant_id}",
            headers=vapi_headers(),
        )
        r.raise_for_status()
        assistant = r.json()
        transcriber = assistant.get("transcriber", {})

        # Nova-3 : keyterm accepte mots simples ET phrases
        termes = [k.strip() for k in keyterms if k.strip() and not k.startswith("---")]
        transcriber["keyterm"] = termes

        print(f"   {len(termes)} termes envoyés à Deepgram Nova-3")

        r = c.patch(
            f"{VAPI_BASE_URL}/assistant/{assistant_id}",
            headers=vapi_headers(),
            json={"transcriber": transcriber},
        )
        if not r.is_success:
            print(f"Vapi error: {r.text}")
        r.raise_for_status()
        return r.json()