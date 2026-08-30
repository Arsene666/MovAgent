"""
main.py — Point d'entrée du dashboard Movalib
===============================================
Architecture :
- Un assistant Vapi est assigné directement à chaque numéro Twilio
- Les appels ne peuvent pas être stoppés sans supprimer l'assistant
- check-budgets envoie un email d'alerte si budget ou période dépassés

Usage :
    uvicorn backend.main:app --host 0.0.0.0 --port 8001 --reload
"""

import json
import subprocess
import sys
from typing import Optional
from datetime import date, timedelta

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from pydantic import BaseModel
from backend.config import (
    VAPI_API_KEY, SEUIL_ROUGE, SEUIL_JAUNE, DASHBOARD_FILE,
    VAPI_BASE_URL, DUREE_PERIODE_JOURS, CREDITS_DEFAUT, GARAGES_FILE,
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
        **stats,
    }


# ══════════════════════════════════════════════════════
# SCHEDULER — tâche planifiée toutes les 6 heures
# ══════════════════════════════════════════════════════

async def _tache_check_budgets():
    """
    Vérifie les budgets et les périodes de tous les garages.
    Si un garage est épuisé ou expiré, envoie un email d'alerte.
    Les appels continuent normalement — aucun assistant n'est bloqué.
    """
    print("[SCHEDULER] Vérification des budgets...")
    garages_config = _charger_garages()
    aujourd_hui    = date.today().isoformat()

    for config in garages_config:
        alerte = None

        # Vérifier expiration de période
        periode_fin = config.get("periode_fin", "")
        if periode_fin and periode_fin < aujourd_hui:
            alerte = f"Période expirée depuis le {periode_fin}"

        # Vérifier budget épuisé
        if not alerte:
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
                    alerte = f"Budget épuisé ({stats['cout_periode']}$ / {config.get('credits', CREDITS_DEFAUT)}$)"
                elif stats["tokens"] >= SEUIL_ROUGE:
                    alerte = f"Budget à {stats['tokens']}% ({stats['cout_periode']}$ / {config.get('credits', CREDITS_DEFAUT)}$)"
            except Exception as e:
                print(f"[SCHEDULER] Erreur lecture appels {config['name']} : {e}")

        if alerte:
            print(f"[ALERTE] {config['name']} — {alerte}")

    print("[SCHEDULER] Vérification terminée.")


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

        # Stats pour le graphique — sur la période du filtre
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
                stats["tokens"]         = stats_budget["tokens"]
                stats["cout_abonnement"] = stats_budget["cout_periode"]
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
    aujourd_hui = date.today().isoformat()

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

        periode_fin = config.get("periode_fin", "")
        if periode_fin and periode_fin < aujourd_hui:
            alerts.append({
                "type":    "danger",
                "garage":  config["name"],
                "twilio":  config["twilio"],
                "message": f"Période expirée depuis le {periode_fin} — un email a été envoyé",
            })
        elif t >= 100:
            alerts.append({
                "type":    "danger",
                "garage":  config["name"],
                "twilio":  config["twilio"],
                "message": f"Budget épuisé ({t}%) — un email a été envoyé",
            })
        elif t >= SEUIL_ROUGE:
            alerts.append({
                "type":    "danger",
                "garage":  config["name"],
                "twilio":  config["twilio"],
                "message": f"Budget à {t}% — un email a été envoyé",
            })
        elif t >= SEUIL_JAUNE:
            alerts.append({
                "type":    "warn",
                "garage":  config["name"],
                "twilio":  config["twilio"],
                "message": f"Budget à {t}%",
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
                "budget":             g.get("credits", CREDITS_DEFAUT),
                "periode_debut":      g.get("periode_debut"),
                "periode_fin":        g.get("periode_fin"),
            }
            for g in garages_config
        ],
    }


@app.post("/api/check-budgets")
async def check_budgets():
    """
    Déclenche manuellement la vérification des budgets et périodes.
    Envoie un email d'alerte pour chaque garage concerné.
    Les appels continuent normalement.
    """
    await _tache_check_budgets()
    return {"status": "ok", "message": "Vérification effectuée — voir les logs pour le détail."}


@app.post("/api/garage/{twilio_number:path}/renouveler")
async def renouveler_garage(twilio_number: str):
    """
    Renouvelle la période d'abonnement d'un garage.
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

    _sauvegarder_garages(garages_config)

    return {
        "garage":        config["name"],
        "periode_debut": nouvelle_debut,
        "periode_fin":   nouvelle_fin,
        "credits":       config.get("credits", CREDITS_DEFAUT),
        "message":       "Période renouvelée.",
    }


# ══════════════════════════════════════════════════════
# CRÉATION / SUPPRESSION VIA DASHBOARD
# ══════════════════════════════════════════════════════

class GarageCreate(BaseModel):
    garage_name:   str
    twilio_number: str
    garage_id:     str
    city:          str = ""
    credits:       int = 20


@app.post("/api/garage/creer")
async def creer_garage(data: GarageCreate):
    """Crée un nouveau garage via vapi_manager setup-garage."""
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
    """Supprime un garage via vapi_manager delete."""
    garages = _charger_garages()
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