"""
vapi.py — Appels à l'API Vapi
==============================
Toutes les fonctions qui communiquent avec l'API Vapi sont ici.
Si l'API Vapi change, c'est ici qu'on corrige.
"""

import json
import httpx
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo
from backend.config import (
    VAPI_API_KEY, VAPI_BASE_URL,
    JOURS_HISTORIQUE, VAPI_LIMIT, GARAGES_FILE
)

TIMEZONE_FR = ZoneInfo("Europe/Paris")


def vapi_headers() -> dict:
    return {
        "Authorization": f"Bearer {VAPI_API_KEY}",
        "Content-Type": "application/json",
    }


def charger_garages() -> list:
    """
    Charge la liste des garages depuis garages.json.
    Ce fichier est le seul endroit à modifier pour gérer les garages.
    """
    with open(GARAGES_FILE, "r", encoding="utf-8") as f:
        return json.load(f)


async def fetch_calls_periode(date_debut: str = None, date_fin: str = None) -> list:
    """
    Récupère TOUS les appels du compte sur une période donnée.
    - date_debut : format ISO YYYY-MM-DD (défaut : J-7)
    - date_fin   : format ISO YYYY-MM-DD (défaut : aujourd'hui)

    Le filtrage par garage se fait ensuite via phone_number_id
    dans filtrer_appels_garage().
    """
    maintenant = datetime.now(timezone.utc)

    if date_debut:
        since = datetime.strptime(date_debut, "%Y-%m-%d").replace(
            hour=0, minute=0, second=0, tzinfo=TIMEZONE_FR
        ).astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    else:
        since = (
            maintenant - timedelta(days=JOURS_HISTORIQUE)
        ).strftime("%Y-%m-%dT%H:%M:%SZ")

    params = {"createdAtGe": since, "limit": VAPI_LIMIT}

    if date_fin:
        until = datetime.strptime(date_fin, "%Y-%m-%d").replace(
            hour=23, minute=59, second=59, tzinfo=TIMEZONE_FR
        ).astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        params["createdAtLe"] = until

    async with httpx.AsyncClient(timeout=60) as client:
        resp = await client.get(
            f"{VAPI_BASE_URL}/call",
            headers=vapi_headers(),
            params=params,
        )
        if not resp.is_success:
            print(f"Vapi error {resp.status_code}: {resp.text[:500]}")
        resp.raise_for_status()
        data = resp.json()
        # Vapi peut retourner soit un tableau soit un objet paginé { results: [...] }
        if isinstance(data, list):
            return data
        return data.get("results", data.get("data", []))


# Alias pour compatibilité
async def fetch_calls_semaine() -> list:
    return await fetch_calls_periode()


def filtrer_appels_garage(calls: list, phone_number_id: str) -> list:
    """
    Filtre les appels pour ne garder que ceux d'un garage précis.
    Le mapping se fait via phoneNumberId — l'UUID du numéro dans Vapi.
    """
    return [
        c for c in calls
        if (
            c.get("phoneNumberId") == phone_number_id
            or (c.get("phoneNumber", {}) or {}).get("id") == phone_number_id
        )
    ]