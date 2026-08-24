"""
analyse.py — Analyse des appels Vapi
======================================
Contient toute la logique de calcul des statistiques à partir
des données brutes retournées par l'API Vapi.
"""

from datetime import datetime, timedelta, timezone
from collections import defaultdict
from zoneinfo import ZoneInfo
from backend.config import (
    JOURS_HISTORIQUE, MAX_APPELS_RECENTS,
    SEUIL_ROUGE, SEUIL_JAUNE, SEUIL_FREQ, SEUIL_FREQ_MIN,
    NOMS_JOURS
)

TIMEZONE_FR = ZoneInfo("Europe/Paris")


# ══════════════════════════════════════════════════════
# HELPERS
# ══════════════════════════════════════════════════════

def get_duree(call: dict) -> float:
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


def classifier_appel(call: dict) -> str:
    """
    Classifie un appel selon les tools appelés et leur résultat.

    - rdv          : sendAppointment appelé et réussi
    - rdv_partiel  : sendAppointment réussi ET sendMail aussi (prestation partielle)
    - fallback     : sendMail uniquement (pas de RDV possible)
    - echec        : ni RDV ni SMS
    """
    messages = call.get("messages", []) or []
    rdv_ok  = False
    sms_ok  = False

    for msg in messages:
        role = msg.get("role", "")
        name = (
            msg.get("name")
            or msg.get("toolName")
            or (msg.get("function", {}) or {}).get("name", "")
            or ""
        )

        # On cherche les tool-call-result pour connaître le résultat
        if role == "tool" and name == "sendAppointment":
            # Vérifier si le résultat indique un succès
            content = msg.get("content", "") or ""
            result  = msg.get("result", "") or ""
            texte   = str(content) + str(result)
            # Un échec contient généralement error, failed, erreur, échec
            if any(k in texte.lower() for k in ["error", "failed", "erreur", "échec", "exception"]):
                pass  # sendAppointment échoué — on ne compte pas
            else:
                rdv_ok = True

        elif role == "tool" and name == "sendMail":
            content = msg.get("content", "") or ""
            result  = msg.get("result", "") or ""
            texte   = str(content) + str(result)
            if not any(k in texte.lower() for k in ["error", "failed", "erreur", "échec", "exception"]):
                sms_ok = True

    if rdv_ok and sms_ok:
        return "rdv_partiel"
    if rdv_ok:
        return "rdv"
    if sms_ok:
        return "fallback"
    return "echec"


def get_caller_number(call: dict) -> str | None:
    customer = call.get("customer", {}) or {}
    return customer.get("number") or call.get("callerPhoneNumber")


def format_duree(secondes: float) -> str:
    if secondes <= 0:
        return "0s"
    m, s = divmod(int(secondes), 60)
    return f"{m}m{s:02d}s" if m else f"{s}s"


def statut_credits(pct: int) -> str:
    if pct >= SEUIL_ROUGE:
        return "danger"
    if pct >= SEUIL_JAUNE:
        return "warn"
    return "ok"


def _construire_jours(date_debut: str = None, date_fin: str = None):
    """
    Construit la liste des jours de la période.
    Si date_debut/date_fin sont fournis, utilise cette plage.
    Sinon, utilise les 7 derniers jours glissants.
    """
    maintenant = datetime.now(TIMEZONE_FR)

    if date_debut:
        debut = datetime.strptime(date_debut, "%Y-%m-%d").replace(tzinfo=TIMEZONE_FR)
    else:
        debut = maintenant - timedelta(days=JOURS_HISTORIQUE - 1)

    if date_fin:
        fin = datetime.strptime(date_fin, "%Y-%m-%d").replace(tzinfo=TIMEZONE_FR)
    else:
        fin = maintenant

    # Construire la liste des jours entre debut et fin
    nb_jours = (fin.date() - debut.date()).days + 1
    nb_jours = max(1, min(nb_jours, 90))  # Limite à 90 jours max

    jours_labels = []
    jours_noms   = []
    for i in range(nb_jours):
        dt = debut + timedelta(days=i)
        jours_labels.append(dt.strftime("%d/%m"))
        jours_noms.append(f"{NOMS_JOURS[dt.weekday()]} {dt.strftime('%d/%m')}")

    return jours_labels, jours_noms


# ══════════════════════════════════════════════════════
# ANALYSE PRINCIPALE
# ══════════════════════════════════════════════════════

def analyser_appels(
    calls: list,
    budget_semaine: float,
    date_debut: str = None,
    date_fin: str = None,
) -> dict:
    """
    Calcule toutes les statistiques d'un garage à partir de ses appels.
    Accepte une plage de dates optionnelle (YYYY-MM-DD).
    """
    jours_labels, jours_noms = _construire_jours(date_debut, date_fin)

    calls_par_jour    = {j: 0 for j in jours_labels}
    rdv_par_jour      = {j: 0 for j in jours_labels}
    partial_par_jour  = {j: 0 for j in jours_labels}
    fb_par_jour       = {j: 0 for j in jours_labels}
    ko_par_jour       = {j: 0 for j in jours_labels}

    total_calls    = 0
    total_rdv      = 0
    total_partiel  = 0
    total_fallback = 0
    total_echec    = 0
    total_duree    = 0.0
    total_cout     = 0.0
    freq_nums      = defaultdict(int)
    appels_recents = []

    for call in calls:
        total_calls += 1

        created   = call.get("createdAt", "")
        jour_str  = None
        heure_str = "—"
        if created:
            try:
                dt        = datetime.fromisoformat(created.replace("Z", "+00:00")).astimezone(TIMEZONE_FR)
                jour_str  = dt.strftime("%d/%m")
                heure_str = dt.strftime("%H:%M")
            except Exception:
                pass

        duree = get_duree(call)
        total_duree += duree

        cout = call.get("cost", 0) or 0
        total_cout += cout

        result = classifier_appel(call)

        if result == "rdv":
            total_rdv += 1
            if jour_str and jour_str in rdv_par_jour:
                rdv_par_jour[jour_str] += 1
        elif result == "rdv_partiel":
            total_rdv     += 1
            total_partiel += 1
            if jour_str and jour_str in rdv_par_jour:
                rdv_par_jour[jour_str] += 1
            if jour_str and jour_str in partial_par_jour:
                partial_par_jour[jour_str] += 1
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

        caller = get_caller_number(call)
        if caller:
            freq_nums[caller] += 1

        if len(appels_recents) < MAX_APPELS_RECENTS:
            appels_recents.append({
                "heure":  heure_str,
                "duree":  format_duree(duree),
                "result": result,
                "cout":   f"${cout:.3f}",
                "caller": caller or "—",
            })

    tokens_pct = (
        min(100, round((total_cout / budget_semaine) * 100))
        if budget_semaine > 0 else 0
    )

    freq_list = [
        {"num": num, "count": count, "hot": count >= SEUIL_FREQ}
        for num, count in sorted(freq_nums.items(), key=lambda x: -x[1])
        if count >= SEUIL_FREQ_MIN
    ]

    total_dans_freq = sum(count for count in freq_nums.values() if count >= SEUIL_FREQ_MIN)
    autres = total_calls - total_dans_freq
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
        "calls_week":     total_calls,
        "rdv_week":       total_rdv,
        "partiel_week":   total_partiel,
        "fallback_week":  total_fallback,
        "echec_week":     total_echec,
        "cout_week":      round(total_cout, 3),
        "budget_semaine": budget_semaine,
        "tokens":         tokens_pct,
        "duree_moy":      format_duree(duree_moy),
        "tx_succes":      tx_succes,
        "calls7":         list(calls_par_jour.values()),
        "jours":          list(calls_par_jour.keys()),
        "jours_noms":     jours_noms,
        "outcomes7": {
            "rdv":      list(rdv_par_jour.values()),
            "partiel":  list(partial_par_jour.values()),
            "fallback": list(fb_par_jour.values()),
            "echec":    list(ko_par_jour.values()),
        },
        "freq":   freq_list,
        "recent": appels_recents,
    }