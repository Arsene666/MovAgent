"""
main.py — Point d'entrée du dashboard Movalib
===============================================
Nouvelle architecture :
- Le numéro Twilio n'a jamais d'assistant assigné dans Vapi
- Le Server URL (/vapi/server-url) décide dynamiquement quel assistant
  utiliser à chaque appel, après vérification du budget et de la période
- disable/enable modifient garages.json (champ actif) sans toucher à Vapi

Usage :
    uvicorn backend.main:app --host 0.0.0.0 --port 8001 --reload
"""



import sys
import json
import subprocess
from typing import Optional
from datetime import date, timedelta
from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from pydantic import BaseModel

from backend.config import (
    VAPI_API_KEY, SEUIL_ROUGE, SEUIL_JAUNE, DASHBOARD_FILE,
    VAPI_BASE_URL, DUREE_PERIODE_JOURS, CREDITS_DEFAUT, GARAGES_FILE
)
from backend.vapi import charger_garages, fetch_calls_periode, filtrer_appels_garage
from backend.analyse import analyser_appels, statut_credits


# ══════════════════════════════════════════════════════
# APP
# ══════════════════════════════════════════════════════

app = FastAPI(title="Movalib Dashboard API", version="2.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


# ══════════════════════════════════════════════════════
# HELPERS
# ══════════════════════════════════════════════════════

def _charger_garages() -> list:
    with open(GARAGES_FILE, "r", encoding="utf-8") as f:
        return json.load(f)


def _sauvegarder_garages(garages: list):
    with open(GARAGES_FILE, "w", encoding="utf-8") as f:
        json.dump(garages, f, ensure_ascii=False, indent=2)


def _build_garage_result(config: dict, stats: dict) -> dict:
    """Assemble le résultat final d'un garage pour le dashboard."""
    statut = statut_credits(stats["tokens"])
    last   = (
        f"à {stats['recent'][0]['heure']}"
        if stats["recent"] else "aucun appel"
    )
    return {
        "twilio":        config["twilio"],
        "name":          config["name"],
        "city":          config["city"],
        "status":        statut,
        "last":          last,
        "periode_debut": config.get("periode_debut"),
        "periode_fin":   config.get("periode_fin"),
        "budget":        config.get("credits", CREDITS_DEFAUT),
        "actif":         config.get("actif", True),
        **stats,
    }


def _garage_actif(config: dict) -> bool:
    """Vérifie si un garage est actif (champ actif + période non expirée + budget non épuisé)."""
    if not config.get("actif", True):
        return False
    periode_fin = config.get("periode_fin", "")
    if periode_fin and periode_fin < date.today().isoformat():
        return False
    return True


# ══════════════════════════════════════════════════════
# ENDPOINTS DASHBOARD
# ══════════════════════════════════════════════════════

@app.get("/api/garages")
async def get_all_garages(
    date_debut: Optional[str] = None,
    date_fin:   Optional[str] = None,
):
    """Retourne les stats de tous les garages sur la période choisie."""
    garages_config = _charger_garages()

    try:
        tous_les_appels = await fetch_calls_periode(date_debut, date_fin)
    except Exception as e:
        msg = str(e)
        if "400" in msg or "retention" in msg.lower():
            raise HTTPException(
                status_code=400,
                detail="Plan Vapi : historique limité aux 14 derniers jours."
            )
        raise HTTPException(status_code=502, detail=f"Erreur API Vapi : {e}")

    results = []
    for config in garages_config:
        phone_id      = config.get("phone_number_id", "")
        budget        = float(config.get("credits", CREDITS_DEFAUT))
        appels_garage = filtrer_appels_garage(tous_les_appels, phone_id)

        # Stats pour le graphique sur la période du filtre
        stats = analyser_appels(appels_garage, budget, date_debut, date_fin)

        # % budget calculé sur la période d'abonnement
        if config.get("periode_debut") and config.get("periode_fin"):
            try:
                appels_periode        = await fetch_calls_periode(
                    config.get("periode_debut"),
                    config.get("periode_fin")
                )
                appels_garage_periode = filtrer_appels_garage(appels_periode, phone_id)
                stats_budget          = analyser_appels(
                    appels_garage_periode, budget,
                    periode_debut=config.get("periode_debut"),
                    periode_fin=config.get("periode_fin"),
                )
                stats["tokens"]    = stats_budget["tokens"]
                stats["cout_week"] = stats_budget["cout_week"]
            except Exception:
                pass

        results.append(_build_garage_result(config, stats))

    return results


@app.get("/api/garage/{twilio_number:path}")
async def get_garage_detail(
    twilio_number: str,
    date_debut: Optional[str] = None,
    date_fin:   Optional[str] = None,
):
    """Retourne le détail complet d'un garage."""
    garages_config = _charger_garages()
    config = next((g for g in garages_config if g["twilio"] == twilio_number), None)
    if not config:
        raise HTTPException(status_code=404, detail="Garage non trouvé")

    tous_les_appels = await fetch_calls_periode(date_debut, date_fin)
    appels_garage   = filtrer_appels_garage(tous_les_appels, config["phone_number_id"])
    stats           = analyser_appels(
        appels_garage,
        float(config.get("credits", CREDITS_DEFAUT)),
        date_debut, date_fin,
        config.get("periode_debut"),
        config.get("periode_fin"),
    )

    return {
        "twilio":        config["twilio"],
        "name":          config["name"],
        "city":          config["city"],
        "periode_debut": config.get("periode_debut"),
        "periode_fin":   config.get("periode_fin"),
        "budget":        config.get("credits", CREDITS_DEFAUT),
        "actif":         config.get("actif", True),
        **stats,
    }


@app.get("/api/alerts")
async def get_alerts(
    date_debut: Optional[str] = None,
    date_fin:   Optional[str] = None,
):
    """Retourne toutes les alertes actives."""
    garages_config  = _charger_garages()
    tous_les_appels = await fetch_calls_periode(date_debut, date_fin)
    alerts = []

    for config in garages_config:
        appels = filtrer_appels_garage(tous_les_appels, config["phone_number_id"])
        stats  = analyser_appels(
            appels,
            float(config.get("credits", CREDITS_DEFAUT)),
            date_debut, date_fin,
            config.get("periode_debut"),
            config.get("periode_fin"),
        )
        t = stats["tokens"]

        if not config.get("actif", True):
            alerts.append({
                "type":    "danger",
                "garage":  config["name"],
                "twilio":  config["twilio"],
                "message": "Agent desactive manuellement",
            })
        elif periode_fin := config.get("periode_fin"):
            if periode_fin < date.today().isoformat():
                alerts.append({
                    "type":    "danger",
                    "garage":  config["name"],
                    "twilio":  config["twilio"],
                    "message": "Abonnement expire",
                })
        elif t >= SEUIL_ROUGE:
            alerts.append({
                "type":    "danger",
                "garage":  config["name"],
                "twilio":  config["twilio"],
                "message": f"Credits a {t}% — Renouvellement recommande",
            })
        elif t >= SEUIL_JAUNE:
            alerts.append({
                "type":    "warn",
                "garage":  config["name"],
                "twilio":  config["twilio"],
                "message": f"Credits a {t}%",
            })

    return alerts


@app.get("/api/health")
async def health():
    """Vérifie la configuration du backend."""
    garages_config = _charger_garages()
    return {
        "status":             "ok",
        "vapi_key_set":       bool(VAPI_API_KEY),
        "garages_configures": len(garages_config),
        "garages": [
            {
                "name":               g["name"],
                "phone_number_id_set": bool(g.get("phone_number_id")),
                "assistant_id_set":   bool(g.get("assistant_id")),
                "actif":              g.get("actif", True),
                "budget":             g.get("credits", CREDITS_DEFAUT),
                "periode_debut":      g.get("periode_debut"),
                "periode_fin":        g.get("periode_fin"),
            }
            for g in garages_config
        ],
    }


# ══════════════════════════════════════════════════════
# GESTION DES ABONNEMENTS
# ══════════════════════════════════════════════════════

@app.post("/api/check-budgets")
async def check_budgets():
    """
    Vérifie le budget et la période de tous les garages.
    Marque actif=false dans garages.json pour les garages épuisés ou expirés.
    Le Server URL refusera automatiquement les prochains appels.
    """
    garages_config = _charger_garages()
    desactives     = []
    aujourd_hui    = date.today().isoformat()
    modifie        = False

    for i, config in enumerate(garages_config):
        if not config.get("actif", True):
            continue  # déjà désactivé

        raison = None

        # Vérifier période expirée
        periode_fin = config.get("periode_fin", "")
        if periode_fin and periode_fin < aujourd_hui:
            raison = "periode_expiree"

        # Vérifier budget épuisé
        if not raison:
            try:
                appels        = await fetch_calls_periode(
                    config.get("periode_debut"),
                    config.get("periode_fin")
                )
                appels_garage = filtrer_appels_garage(appels, config["phone_number_id"])
                stats         = analyser_appels(
                    appels_garage,
                    float(config.get("credits", CREDITS_DEFAUT)),
                    periode_debut=config.get("periode_debut"),
                    periode_fin=config.get("periode_fin"),
                )
                if stats["tokens"] >= 100:
                    raison = "budget_epuise"
            except Exception:
                pass

        if raison:
            garages_config[i]["actif"] = False
            modifie = True
            desactives.append({
                "garage": config["name"],
                "twilio": config["twilio"],
                "raison": raison,
            })

    if modifie:
        _sauvegarder_garages(garages_config)

    return {
        "verifies":   len(garages_config),
        "desactives": desactives,
    }


@app.post("/api/garage/{twilio_number:path}/disable")
async def disable_garage(twilio_number: str):
    """Désactive manuellement un garage via l'API."""
    garages_config = _charger_garages()
    idx = next((i for i, g in enumerate(garages_config) if g["twilio"] == twilio_number), None)
    if idx is None:
        raise HTTPException(status_code=404, detail="Garage non trouvé")

    garages_config[idx]["actif"] = False
    _sauvegarder_garages(garages_config)
    return {"status": "disabled", "garage": garages_config[idx]["name"]}


@app.post("/api/garage/{twilio_number:path}/enable")
async def enable_garage(twilio_number: str):
    """Réactive manuellement un garage via l'API."""
    garages_config = _charger_garages()
    idx = next((i for i, g in enumerate(garages_config) if g["twilio"] == twilio_number), None)
    if idx is None:
        raise HTTPException(status_code=404, detail="Garage non trouvé")

    garages_config[idx]["actif"] = True
    _sauvegarder_garages(garages_config)
    return {"status": "enabled", "garage": garages_config[idx]["name"]}


@app.post("/api/garage/{twilio_number:path}/renouveler")
async def renouveler_garage(twilio_number: str):
    """
    Renouvelle l'abonnement d'un garage :
    - Calcule la nouvelle periode_debut et periode_fin
    - Remet actif=true
    - Met à jour garages.json
    """
    garages_config = _charger_garages()
    idx = next((i for i, g in enumerate(garages_config) if g["twilio"] == twilio_number), None)
    if idx is None:
        raise HTTPException(status_code=404, detail="Garage non trouvé")

    config         = garages_config[idx]
    aujourd_hui    = date.today()
    nouvelle_debut = aujourd_hui.isoformat()
    nouvelle_fin   = (aujourd_hui + timedelta(days=DUREE_PERIODE_JOURS)).isoformat()

    garages_config[idx]["periode_debut"] = nouvelle_debut
    garages_config[idx]["periode_fin"]   = nouvelle_fin
    garages_config[idx]["actif"]         = True

    _sauvegarder_garages(garages_config)

    return {
        "garage":        config["name"],
        "periode_debut": nouvelle_debut,
        "periode_fin":   nouvelle_fin,
        "credits":       config.get("credits", CREDITS_DEFAUT),
        "actif":         True,
        "message":       "Abonnement renouvelé. L'agent accepte à nouveau les appels.",
    }

class GarageCreate(BaseModel):
    garage_name:   str
    twilio_number: str
    garage_id:     str
    city:          str = ""
    credits:       int = 20


@app.post("/api/garage/creer")
async def creer_garage(data: GarageCreate):
    """
    Crée un nouveau garage via vapi_manager setup-garage.
    Appelle la commande CLI en sous-processus.
    """
    cmd = [
        sys.executable, "-m", "vapi_manager",
        "setup-garage",
        data.garage_name,
        data.twilio_number,
        data.garage_id,
        data.city,
        str(data.credits),
    ]
    try:
        result = subprocess.run(
            cmd,
            input="oui\n",
            capture_output=True,
            text=True,
            timeout=60,
            encoding="utf-8",
            env={**__import__("os").environ, "PYTHONIOENCODING": "utf-8"},
        )
        if result.returncode != 0:
            raise HTTPException(status_code=500, detail=result.stderr or result.stdout)
        return {"status": "ok", "message": result.stdout}
    except subprocess.TimeoutExpired:
        raise HTTPException(status_code=504, detail="Timeout — la création a pris trop de temps")
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/api/garage/{twilio_number:path}/supprimer")
async def supprimer_garage(twilio_number: str):
    """
    Supprime un garage via vapi_manager delete.
    Trouve l'assistant_id depuis garages.json puis appelle la commande CLI.
    """
    garages = charger_garages()
    garage  = next((g for g in garages if g["twilio"] == twilio_number), None)
    if not garage:
        raise HTTPException(status_code=404, detail="Garage non trouvé")

    assistant_id = garage.get("assistant_id", "")
    if not assistant_id:
        raise HTTPException(status_code=400, detail="assistant_id manquant dans garages.json")

    cmd = [sys.executable, "-m", "vapi_manager", "delete", assistant_id]
    try:
        result = subprocess.run(
            cmd,
            input="oui\n",
            capture_output=True,
            text=True,
            timeout=30,
            encoding="utf-8",
            env={**__import__("os").environ, "PYTHONIOENCODING": "utf-8"},
        )
        if result.returncode != 0:
            raise HTTPException(status_code=500, detail=result.stderr or result.stdout)
        return {"status": "ok", "message": result.stdout}
    except subprocess.TimeoutExpired:
        raise HTTPException(status_code=504, detail="Timeout")
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/")
async def serve_dashboard():
    """Sert le dashboard HTML."""
    return FileResponse(DASHBOARD_FILE)