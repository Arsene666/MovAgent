"""
Backend FastAPI — Dashboard Agent IA Movalib
Sert les données du dashboard en appelant l'API Vapi.

Usage :
    pip install fastapi uvicorn httpx python-dotenv
    uvicorn dashboard_backend:app --host 0.0.0.0 --port 8000 --reload

Variables d'environnement (.env) :
    VAPI_API_KEY=ta_cle_vapi
    ASSISTANT_ID=ton_assistant_id

Pour ajouter / supprimer un garage :
    Modifier uniquement le fichier garages.json — pas besoin de toucher au code.
"""

import os
import json
import httpx
from datetime import datetime, timedelta, timezone
from collections import defaultdict
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from dotenv import load_dotenv

load_dotenv()

VAPI_API_KEY  = os.getenv("VAPI_API_KEY", "")
ASSISTANT_ID  = os.getenv("ASSISTANT_ID", "")
VAPI_BASE_URL = "https://api.vapi.ai"

# ── Seuils couleur barre crédits ──
# Vert  : < 60%  → consommation normale
# Jaune : 60-79% → à surveiller
# Rouge : >= 80% → rechargement recommandé
SEUIL_ROUGE  = 80
SEUIL_JAUNE  = 60

# Seuil numéros fréquents
SEUIL_FREQ = 5


# ══════════════════════════════════════════════════════
# CHARGEMENT GARAGES
# ══════════════════════════════════════════════════════

def charger_garages() -> list:
    chemin = os.path.join(os.path.dirname(__file__), "garages.json")
    with open(chemin, "r", encoding="utf-8") as f:
        return json.load(f)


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
# VAPI
# ══════════════════════════════════════════════════════

def vapi_headers() -> dict:
    return {
        "Authorization": f"Bearer {VAPI_API_KEY}",
        "Content-Type": "application/json",
    }


async def fetch_calls_semaine() -> list:
    """
    Récupère tous les appels des 7 derniers jours en un seul appel API.
    Les appels sont ensuite filtrés par garage côté Python.
    """
    since = (
        datetime.now(timezone.utc) - timedelta(days=7)
    ).strftime("%Y-%m-%dT%H:%M:%SZ")

    params = {
        "assistantId": ASSISTANT_ID,
        "createdAtGe": since,
        "limit": 1000,
    }

    async with httpx.AsyncClient(timeout=30) as client:
        resp = await client.get(
            f"{VAPI_BASE_URL}/call",
            headers=vapi_headers(),
            params=params,
        )
        resp.raise_for_status()
        return resp.json()


def filtrer_appels_garage(calls: list, phone_number_id: str) -> list:
    """
    Filtre les appels d'un garage via son phoneNumberId Vapi.
    C'est l'UUID visible dans Vapi > Phone Numbers.
    """
    return [
        c for c in calls
        if (c.get("phoneNumberId") == phone_number_id
            or (c.get("phoneNumber", {}) or {}).get("id") == phone_number_id)
    ]


# ══════════════════════════════════════════════════════
# HELPERS
# ══════════════════════════════════════════════════════

def _get_duree(call: dict) -> float:
    """
    Récupère la durée d'un appel en secondes.
    Vapi peut retourner 'duration', 'durationSeconds' ou rien.
    En dernier recours on calcule depuis startedAt/endedAt.
    """
    duree = call.get("duration", 0) or call.get("durationSeconds", 0) or 0
    if duree == 0:
        started = call.get("startedAt", "")
        ended   = call.get("endedAt", "")
        if started and ended:
            try:
                d1 = datetime.fromisoformat(started.replace("Z", "+00:00"))
                d2 = datetime.fromisoformat(ended.replace("Z", "+00:00"))
                duree = max(0, (d2 - d1).total_seconds())
            except Exception:
                pass
    return duree


def _classifier_appel(call: dict) -> str:
    """
    Classifie le résultat d'un appel :

    RDV pris  → create_appointment a été appelé
    Transmis  → send_sms a été appelé ET create_appointment n'a PAS été appelé
    Échec     → ni create_appointment ni send_sms n'ont été appelés
    """
    messages = call.get("messages", []) or []

    a_rdv = False
    a_sms = False

    for msg in messages:
        # Vapi peut stocker le nom du tool à différents endroits selon la version
        name = (
            msg.get("name")
            or msg.get("toolName")
            or (msg.get("function", {}) or {}).get("name", "")
            or ""
        )
        if name == "create_appointment":
            a_rdv = True
        if name == "send_sms":
            a_sms = True

    if a_rdv:
        return "rdv"
    if a_sms:
        return "fallback"
    return "echec"


def _get_caller_number(call: dict) -> str | None:
    customer = call.get("customer", {}) or {}
    return customer.get("number") or call.get("callerPhoneNumber")


def _format_duree(secondes: float) -> str:
    if secondes <= 0:
        return "0s"
    m, s = divmod(int(secondes), 60)
    return f"{m}m{s:02d}s" if m else f"{s}s"


def _statut_credits(pct: int) -> str:
    """
    Statut basé uniquement sur les crédits consommés.
    Indépendant des numéros fréquents.
    """
    if pct >= SEUIL_ROUGE:
        return "danger"
    if pct >= SEUIL_JAUNE:
        return "warn"
    return "ok"


# ══════════════════════════════════════════════════════
# ANALYSE
# ══════════════════════════════════════════════════════

def analyser_appels(calls: list, budget_semaine: float) -> dict:
    """
    Calcule toutes les stats d'un garage.

    CALCUL DES CRÉDITS :
    ─────────────────────
    Vapi facture en dollars ($) par minute.
    budget_semaine = budget en $ défini dans garages.json (ex: 10.00)
    total_cout     = somme des coûts ($) de tous les appels de la semaine

    Formule :
        tokens_pct = (total_cout / budget_semaine) × 100

    Exemple :
        total_cout     = $2.80
        budget_semaine = $10.00
        tokens_pct     = (2.80 / 10.00) × 100 = 28%

    Couleurs :
        Vert  < 60%  → normal
        Jaune 60-79% → surveiller
        Rouge >= 80% → recharger
    """

    # ── 7 derniers jours dans l'ordre chronologique ──
    maintenant = datetime.now(timezone.utc)
    jours_labels = []
    jours_noms   = []
    NOMS_JOURS   = ["Lun", "Mar", "Mer", "Jeu", "Ven", "Sam", "Dim"]

    for i in range(6, -1, -1):
        dt = maintenant - timedelta(days=i)
        jours_labels.append(dt.strftime("%d/%m"))
        jours_noms.append(f"{NOMS_JOURS[dt.weekday()]} {dt.strftime('%d/%m')}")

    calls_par_jour = {j: 0 for j in jours_labels}
    rdv_par_jour   = {j: 0 for j in jours_labels}
    fb_par_jour    = {j: 0 for j in jours_labels}
    ko_par_jour    = {j: 0 for j in jours_labels}

    total_calls    = 0
    total_rdv      = 0
    total_fallback = 0
    total_echec    = 0
    total_duree    = 0.0
    total_cout     = 0.0
    freq_nums      = defaultdict(int)
    appels_recents = []

    for call in calls:
        total_calls += 1

        # Date
        created  = call.get("createdAt", "")
        jour_str = None
        heure_str = "—"
        if created:
            try:
                dt        = datetime.fromisoformat(created.replace("Z", "+00:00"))
                jour_str  = dt.strftime("%d/%m")
                heure_str = dt.strftime("%H:%M")
            except Exception:
                pass

        # Durée
        duree = _get_duree(call)
        total_duree += duree

        # Coût
        cout = call.get("cost", 0) or 0
        total_cout += cout

        # Résultat
        result = _classifier_appel(call)

        if result == "rdv":
            total_rdv += 1
            if jour_str and jour_str in rdv_par_jour:
                rdv_par_jour[jour_str] += 1
        elif result == "fallback":
            total_fallback += 1
            if jour_str and jour_str in fb_par_jour:
                fb_par_jour[jour_str] += 1
        else:
            total_echec += 1
            if jour_str and jour_str in ko_par_jour:
                ko_par_jour[jour_str] += 1

        if jour_str and jour_str in calls_par_jour:
            calls_par_jour[jour_str] += 1

        # Numéro appelant
        caller = _get_caller_number(call)
        if caller:
            freq_nums[caller] += 1

        # 10 derniers appels
        if len(appels_recents) < 10:
            appels_recents.append({
                "heure":  heure_str,
                "duree":  _format_duree(duree),
                "result": result,
                "cout":   f"${cout:.3f}",
                "caller": caller or "—",
            })

    # ── Crédits ──
    tokens_pct = (
        min(100, round((total_cout / budget_semaine) * 100))
        if budget_semaine > 0 else 0
    )

    # ── Numéros fréquents ──
    # On compte tous les appels affichés dans la liste
    total_dans_freq = sum(
        count for count in freq_nums.values() if count >= 2
    )
    autres = total_calls - total_dans_freq  # appels depuis numéros uniques

    freq_list = [
        {"num": num, "count": count, "hot": count >= SEUIL_FREQ}
        for num, count in sorted(freq_nums.items(), key=lambda x: -x[1])
        if count >= 2
    ]
    # On ajoute une entrée "autres" si des numéros ont appelé une seule fois
    if autres > 0:
        freq_list.append({
            "num":   f"{autres} autre(s) numéro(s)",
            "count": autres,
            "hot":   False,
            "autre": True,
        })

    duree_moy = total_duree / total_calls if total_calls else 0
    tx_succes = round(total_rdv / total_calls * 100) if total_calls else 0

    return {
        "calls_week":    total_calls,
        "rdv_week":      total_rdv,
        "fallback_week": total_fallback,
        "echec_week":    total_echec,
        "cout_week":     round(total_cout, 3),
        "budget_semaine": budget_semaine,
        "tokens":        tokens_pct,
        "duree_moy":     _format_duree(duree_moy),
        "tx_succes":     tx_succes,
        "calls7":        list(calls_par_jour.values()),
        "jours":         list(calls_par_jour.keys()),
        "jours_noms":    jours_noms,   # labels complets pour le graphique
        "outcomes7": {
            "rdv":      list(rdv_par_jour.values()),
            "fallback": list(fb_par_jour.values()),
            "echec":    list(ko_par_jour.values()),
        },
        "freq":   freq_list,
        "recent": appels_recents,
    }


# ══════════════════════════════════════════════════════
# ENDPOINTS
# ══════════════════════════════════════════════════════

@app.get("/api/garages")
async def get_all_garages():
    garages_config = charger_garages()

    try:
        tous_les_appels = await fetch_calls_semaine()
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"Erreur API Vapi : {e}")

    results = []
    for config in garages_config:
        phone_id      = config.get("phone_number_id", "")
        budget        = float(config.get("credits_semaine", 10))
        appels_garage = filtrer_appels_garage(tous_les_appels, phone_id)
        stats         = analyser_appels(appels_garage, budget)
        statut        = _statut_credits(stats["tokens"])
        last          = (
            f"à {stats['recent'][0]['heure']}"
            if stats["recent"] else "aucun appel"
        )

        results.append({
            "twilio": config["twilio"],
            "name":   config["name"],
            "city":   config["city"],
            "status": statut,
            "last":   last,
            **stats,
        })

    return results


@app.get("/api/garage/{twilio_number:path}")
async def get_garage_detail(twilio_number: str):
    garages_config = charger_garages()
    config = next(
        (g for g in garages_config if g["twilio"] == twilio_number), None
    )
    if not config:
        raise HTTPException(status_code=404, detail="Garage non trouvé")

    tous_les_appels = await fetch_calls_semaine()
    appels_garage   = filtrer_appels_garage(
        tous_les_appels, config["phone_number_id"]
    )
    stats = analyser_appels(appels_garage, float(config.get("credits_semaine", 10)))

    return {"twilio": config["twilio"], "name": config["name"],
            "city": config["city"], **stats}


@app.get("/api/alerts")
async def get_alerts():
    garages_config  = charger_garages()
    tous_les_appels = await fetch_calls_semaine()
    alerts = []

    for config in garages_config:
        appels  = filtrer_appels_garage(
            tous_les_appels, config["phone_number_id"]
        )
        stats   = analyser_appels(appels, float(config.get("credits_semaine", 10)))
        t       = stats["tokens"]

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
                    "message": f"{f['num']} a appelé {f['count']}× cette semaine",
                })

    return alerts


@app.get("/api/health")
async def health():
    garages_config = charger_garages()
    return {
        "status":             "ok",
        "vapi_key_set":       bool(VAPI_API_KEY),
        "assistant_id_set":   bool(ASSISTANT_ID),
        "garages_configures": len(garages_config),
        "garages": [
            {
                "name":   g["name"],
                "phone_number_id_set": (
                    g["phone_number_id"] != "REMPLACER_PAR_ID_VAPI"
                    and bool(g["phone_number_id"])
                ),
                "budget_semaine": g.get("credits_semaine", 10),
            }
            for g in garages_config
        ],
    }


@app.get("/")
async def serve_dashboard():
    return FileResponse("dashboard_movalib_v3.html")