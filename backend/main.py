"""
main.py — Point d'entrée du dashboard Movalib
===============================================
Contient uniquement l'application FastAPI et ses endpoints.
La logique métier est dans analyse.py et vapi.py.

Usage (depuis la racine du projet) :
    uvicorn backend.main:app --host 0.0.0.0 --port 8001 --reload
"""

from typing import Optional
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse

from backend.config import VAPI_API_KEY, SEUIL_ROUGE, SEUIL_JAUNE, DASHBOARD_FILE
from backend.vapi import charger_garages, fetch_calls_periode, filtrer_appels_garage
from backend.analyse import analyser_appels, statut_credits


# ══════════════════════════════════════════════════════
# APP
# ══════════════════════════════════════════════════════

app = FastAPI(title="Movalib Dashboard API", version="1.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


# ══════════════════════════════════════════════════════
# HELPER INTERNE
# ══════════════════════════════════════════════════════

def _build_garage_result(config: dict, stats: dict) -> dict:
    """Assemble le résultat final d'un garage pour le dashboard."""
    statut = statut_credits(stats["tokens"])
    last   = (
        f"à {stats['recent'][0]['heure']}"
        if stats["recent"] else "aucun appel"
    )
    return {
        "twilio": config["twilio"],
        "name":   config["name"],
        "city":   config["city"],
        "status": statut,
        "last":   last,
        **stats,
    }


# ══════════════════════════════════════════════════════
# ENDPOINTS
# ══════════════════════════════════════════════════════

@app.get("/api/garages")
async def get_all_garages(
    date_debut: Optional[str] = None,
    date_fin:   Optional[str] = None,
):
    """
    Retourne les stats de tous les garages.
    Paramètres optionnels :
      - date_debut : YYYY-MM-DD (défaut : J-7)
      - date_fin   : YYYY-MM-DD (défaut : aujourd'hui)

    Exemple : /api/garages?date_debut=2026-07-01&date_fin=2026-07-15
    """
    garages_config = charger_garages()

    try:
        tous_les_appels = await fetch_calls_periode(date_debut, date_fin)
    except Exception as e:
        msg = str(e)
        if "400" in msg or "retention" in msg.lower() or "subscription" in msg.lower():
            raise HTTPException(
                status_code=400,
                detail="Votre plan Vapi couvre uniquement les 14 derniers jours. Ajustez la date de début."
            )
        raise HTTPException(status_code=502, detail=f"Erreur API Vapi : {e}")

    results = []
    for config in garages_config:
        phone_id      = config.get("phone_number_id", "")
        budget        = float(config.get("credits_semaine", 10))
        appels_garage = filtrer_appels_garage(tous_les_appels, phone_id)
        stats         = analyser_appels(appels_garage, budget, date_debut, date_fin)
        results.append(_build_garage_result(config, stats))

    return results


@app.get("/api/garage/{twilio_number:path}")
async def get_garage_detail(
    twilio_number: str,
    date_debut: Optional[str] = None,
    date_fin:   Optional[str] = None,
):
    """Retourne le détail complet d'un garage spécifique."""
    garages_config = charger_garages()
    config = next(
        (g for g in garages_config if g["twilio"] == twilio_number), None
    )
    if not config:
        raise HTTPException(status_code=404, detail="Garage non trouvé dans garages.json")

    tous_les_appels = await fetch_calls_periode(date_debut, date_fin)
    appels_garage   = filtrer_appels_garage(tous_les_appels, config["phone_number_id"])
    stats           = analyser_appels(
        appels_garage, float(config.get("credits_semaine", 10)),
        date_debut, date_fin
    )

    return {
        "twilio": config["twilio"],
        "name":   config["name"],
        "city":   config["city"],
        **stats,
    }


@app.get("/api/alerts")
async def get_alerts(
    date_debut: Optional[str] = None,
    date_fin:   Optional[str] = None,
):
    """Retourne toutes les alertes actives (crédits + numéros fréquents)."""
    garages_config  = charger_garages()
    tous_les_appels = await fetch_calls_periode(date_debut, date_fin)
    alerts = []

    for config in garages_config:
        appels = filtrer_appels_garage(tous_les_appels, config["phone_number_id"])
        stats  = analyser_appels(
            appels, float(config.get("credits_semaine", 10)),
            date_debut, date_fin
        )
        t = stats["tokens"]

        if t >= SEUIL_ROUGE:
            alerts.append({
                "type":    "danger",
                "garage":  config["name"],
                "twilio":  config["twilio"],
                "message": f"Crédits à {t}% — Rechargement recommandé",
            })
        elif t >= SEUIL_JAUNE:
            alerts.append({
                "type":    "warn",
                "garage":  config["name"],
                "twilio":  config["twilio"],
                "message": f"Crédits à {t}%",
            })

        for f in stats["freq"]:
            if f.get("hot"):
                alerts.append({
                    "type":    "warn",
                    "garage":  config["name"],
                    "twilio":  config["twilio"],
                    "message": f"{f['num']} a appelé {f['count']}× cette période",
                })

    return alerts


@app.get("/api/health")
async def health():
    """Vérifie la configuration du backend."""
    garages_config = charger_garages()
    return {
        "status":             "ok",
        "vapi_key_set":       bool(VAPI_API_KEY),
        "garages_configures": len(garages_config),
        "garages": [
            {
                "name":   g["name"],
                "phone_number_id_set": (
                    bool(g.get("phone_number_id"))
                    and g["phone_number_id"] != "REMPLACER_PAR_ID_VAPI"
                ),
                "budget_semaine": g.get("credits_semaine", 10),
            }
            for g in garages_config
        ],
    }


@app.get("/")
async def serve_dashboard():
    """Sert le dashboard HTML."""
    return FileResponse(DASHBOARD_FILE)