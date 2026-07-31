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
VAPI_API_KEY  = os.getenv("VAPI_API_KEY", "")
VAPI_BASE_URL = "https://api.vapi.ai"

# ── Fichiers ──
# os.path.dirname(__file__) = dossier backend/
# ".." remonte à la racine du projet
GARAGES_FILE   = os.path.join(os.path.dirname(__file__), "..", "garages.json")
DASHBOARD_FILE = os.path.join(os.path.dirname(__file__), "..", "dashboard_movalib_v3.html")

# ── Fenêtre d'analyse ──
# Nombre de jours d'historique récupérés depuis Vapi
JOURS_HISTORIQUE = 7

# Nombre maximum d'appels récents affichés par garage dans le détail
MAX_APPELS_RECENTS = 10

# Nombre maximum d'appels récupérés depuis l'API Vapi en une requête
VAPI_LIMIT = 1000

# ── Seuils crédits (%) ──
# Vert  : < SEUIL_JAUNE    → consommation normale
# Jaune : SEUIL_JAUNE-79%  → à surveiller
# Rouge : >= SEUIL_ROUGE   → rechargement recommandé
SEUIL_ROUGE = 80
SEUIL_JAUNE = 60

# ── Numéros fréquents ──
# Un numéro est marqué "hot" (rouge) s'il a appelé au moins ce nombre de fois
SEUIL_FREQ = 5

# Un numéro doit avoir appelé au moins ce nombre de fois pour apparaître dans la liste
SEUIL_FREQ_MIN = 2

# ── Jours de la semaine ──
NOMS_JOURS = ["Lun", "Mar", "Mer", "Jeu", "Ven", "Sam", "Dim"]