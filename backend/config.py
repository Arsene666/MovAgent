"""
config.py — Variables de configuration du dashboard Movalib
============================================================
Ce fichier contient toutes les variables susceptibles d'être modifiées
sans toucher au code métier. Modifiez ici en priorité.
"""

import os
from dotenv import load_dotenv

# Remonte à la racine du projet pour charger le .env
load_dotenv(os.path.join(os.path.dirname(__file__), "..", ".env"))

# ── Clés API ──
VAPI_API_KEY        = os.getenv("VAPI_API_KEY", "")
VAPI_BASE_URL       = "https://api.vapi.ai"

# ── Fichiers ──
GARAGES_FILE   = os.path.join(os.path.dirname(__file__), "..", "garages.json")
DASHBOARD_FILE = os.path.join(os.path.dirname(__file__), "..", "dashboard_movalib_v3.html")

# ── Période d'abonnement ──
# Changer DUREE_PERIODE_JOURS à 30 pour passer au mensuel
# (nécessite aussi un upgrade du plan Vapi pour l'historique)
DUREE_PERIODE_JOURS = 14
CREDITS_DEFAUT      = 20

# ── Fenêtre d'analyse par défaut (dashboard global) ──
JOURS_HISTORIQUE   = 7
MAX_APPELS_RECENTS = 10
VAPI_LIMIT         = 1000

# ── Seuils crédits (%) ──
SEUIL_ROUGE = 80
SEUIL_JAUNE = 60

# ── Numéros fréquents ──
SEUIL_FREQ     = 5
SEUIL_FREQ_MIN = 2

# ── Jours de la semaine ──
NOMS_JOURS = ["Lun", "Mar", "Mer", "Jeu", "Ven", "Sam", "Dim"]