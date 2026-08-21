"""
api.py — Appels HTTP vers Vapi
==============================
Toutes les fonctions qui communiquent avec l'API Vapi sont ici.
Si l'API Vapi change, c'est uniquement ici qu'on corrige.
"""

import httpx
from vapi_manager.config import (
    VAPI_API_KEY,
    VAPI_BASE_URL,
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
# ASSISTANTS
# ══════════════════════════════════════════════════════

def get_all_assistants() -> list:
    with httpx.Client(timeout=30) as c:
        r = c.get(f"{VAPI_BASE_URL}/assistant", headers=vapi_headers())
        r.raise_for_status()
        return r.json()


def get_movalib_assistants() -> list:
    from vapi_manager.config import MOVALIB_PREFIX
    return [a for a in get_all_assistants() if a.get("name", "").startswith(MOVALIB_PREFIX)]


def get_assistant(assistant_id: str) -> dict:
    with httpx.Client(timeout=30) as c:
        r = c.get(f"{VAPI_BASE_URL}/assistant/{assistant_id}", headers=vapi_headers())
        r.raise_for_status()
        return r.json()


def create_assistant(payload: dict) -> dict:
    with httpx.Client(timeout=30) as c:
        r = c.post(f"{VAPI_BASE_URL}/assistant", headers=vapi_headers(), json=payload)
        r.raise_for_status()
        return r.json()


def update_assistant(assistant_id: str, payload: dict) -> dict:
    with httpx.Client(timeout=30) as c:
        r = c.patch(f"{VAPI_BASE_URL}/assistant/{assistant_id}", headers=vapi_headers(), json=payload)
        r.raise_for_status()
        return r.json()


def delete_assistant(assistant_id: str) -> None:
    with httpx.Client(timeout=30) as c:
        r = c.delete(f"{VAPI_BASE_URL}/assistant/{assistant_id}", headers=vapi_headers())
        r.raise_for_status()


# ══════════════════════════════════════════════════════
# NUMEROS DE TELEPHONE
# ══════════════════════════════════════════════════════

def import_twilio_number(
    twilio_number: str,
    twilio_account_sid: str,
    twilio_auth_token: str,
    label: str = "",
) -> dict:
    """
    Importe un numéro Twilio dans Vapi avec SMS désactivé.
    Le numéro reste sans assistant assigné — le Server URL gère le routage.
    """
    payload = {
        "provider":          "twilio",
        "number":            twilio_number,
        "twilioAccountSid":  twilio_account_sid,
        "twilioAuthToken":   twilio_auth_token,
        "smsEnabled":        False,
    }
    if label:
        payload["name"] = label

    with httpx.Client(timeout=30) as c:
        r = c.post(f"{VAPI_BASE_URL}/phone-number", headers=vapi_headers(), json=payload)
        if not r.is_success:
            print(f"Vapi error: {r.text}")
        r.raise_for_status()
        return r.json()


def set_phone_number_server_url(phone_number_id: str, server_url: str) -> dict:
    """
    Configure le Server URL sur un numéro Twilio dans Vapi.
    À chaque appel entrant, Vapi consulte ce Server URL pour décider
    quel assistant utiliser et si l'appel doit être accepté.
    """
    with httpx.Client(timeout=30) as c:
        r = c.patch(
            f"{VAPI_BASE_URL}/phone-number/{phone_number_id}",
            headers=vapi_headers(),
            json={"serverUrl": server_url},
        )
        r.raise_for_status()
        return r.json()


def get_all_phone_numbers() -> list:
    with httpx.Client(timeout=30) as c:
        r = c.get(f"{VAPI_BASE_URL}/phone-number", headers=vapi_headers())
        r.raise_for_status()
        return r.json()


def update_assistant_phone_number(phone_number_id: str, assistant_id) -> dict:
    with httpx.Client(timeout=30) as c:
        r = c.patch(
            f"{VAPI_BASE_URL}/phone-number/{phone_number_id}",
            headers=vapi_headers(),
            json={"assistantId": assistant_id},
        )
        r.raise_for_status()
        return r.json()


# ══════════════════════════════════════════════════════
# KEYTERMS
# ══════════════════════════════════════════════════════

def update_keyterms(assistant_id: str, keyterms: list) -> dict:
    """
    Met à jour les keyterms du transcriber Deepgram Nova-3.
    Nova-3 utilise le champ 'keyterm' qui supporte mots simples et phrases.
    """
    with httpx.Client(timeout=30) as c:
        r = c.get(f"{VAPI_BASE_URL}/assistant/{assistant_id}", headers=vapi_headers())
        r.raise_for_status()
        assistant   = r.json()
        transcriber = assistant.get("transcriber", {})
        termes      = [k.strip() for k in keyterms if k.strip() and not k.startswith("---")]
        transcriber["keyterm"] = termes
        print(f"   {len(termes)} termes envoyes a Deepgram Nova-3")
        r = c.patch(
            f"{VAPI_BASE_URL}/assistant/{assistant_id}",
            headers=vapi_headers(),
            json={"transcriber": transcriber},
        )
        if not r.is_success:
            print(f"Vapi error: {r.text}")
        r.raise_for_status()
        return r.json()