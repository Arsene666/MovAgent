# Dashboard Agent IA Téléphonique — Movalib

Dashboard de monitoring en temps réel des appels traités par l'agent IA vocal Movalib,
avec un outil CLI pour gérer les assistants Vapi depuis le terminal.

---

## Structure du projet

```
dashboard_movalib/
├── backend/                       ← API FastAPI du dashboard
│   ├── __init__.py
│   ├── main.py                    ← Endpoints FastAPI
│   ├── config.py                  ← Variables de configuration
│   ├── vapi.py                    ← Appels à l'API Vapi
│   └── analyse.py                 ← Logique de calcul des statistiques
│
├── vapi_manager/                  ← CLI de gestion des assistants Vapi
│   ├── __init__.py
│   ├── __main__.py                ← Permet l'exécution avec python -m vapi_manager
│   ├── main.py                    ← Point d'entrée CLI
│   ├── config.py                  ← Variables et clés API
│   ├── api.py                     ← Appels HTTP vers Vapi
│   └── commands.py                ← Logique métier de chaque commande
│
├── prompts/
│   ├── system_prompt.md           ← Prompt système (source de vérité)
│   └── first_message.txt          ← First message (source de vérité)
│
├── tests/
│   └── run_tests.py               ← Tests automatisés de l'agent
│
├── garages.json                   ← Configuration des garages
├── keyterms_stt.txt               ← Termes automobiles pour Deepgram
├── dashboard_movalib_v3.html      ← Interface du dashboard (Chart.js)
├── .env                           ← Clés API (ne jamais committer)
├── .env.example                   ← Modèle du fichier .env
├── requirements.txt               ← Dépendances Python
└── README.md
```

---

## Installation

### 1. Créer et activer l'environnement virtuel

```bash
python -m venv venv

# Windows
venv\Scripts\activate

# Mac / Linux
source venv/bin/activate
```

### 2. Installer les dépendances

```bash
pip install -r requirements.txt
```

### 3. Configurer les clés API

```bash
cp .env.example .env
```

Renseigner dans `.env` :

```env
VAPI_API_KEY=votre_cle_api_vapi
TEMPLATE_ASSISTANT_ID=id_du_movagent_de_base
TWILIO_ACCOUNT_SID=ACxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx
TWILIO_AUTH_TOKEN=votre_auth_token_twilio
ASSISTANT_ID=id_assistant_pour_les_tests
ANTHROPIC_API_KEY=votre_cle_anthropic   # optionnel, pour les tests LLM
```

---

## Dashboard de monitoring

### Lancer le serveur

```bash
uvicorn backend.main:app --host 0.0.0.0 --port 8001 --reload
```

### Ouvrir le dashboard

```
http://localhost:8001
```

Le dashboard affiche en temps réel pour chaque garage : appels, RDV confirmés,
taux de succès, consommation de crédits, numéros fréquents et historique des appels.
Les graphiques sont générés avec Chart.js (chargé via CDN, pas d'installation requise).

### Endpoints disponibles

| Endpoint | Description |
|---|---|
| `GET /` | Sert le dashboard HTML |
| `GET /api/garages` | Stats de tous les garages |
| `GET /api/garage/{twilio}` | Détail d'un garage |
| `GET /api/alerts` | Alertes actives |
| `GET /api/health` | Vérification de la configuration |

### Couleurs de la barre de crédits

| Couleur | Condition | Action |
|---|---|---|
| 🟢 Vert | < 60% du budget | Normal |
| 🟡 Jaune | 60–79% | À surveiller |
| 🔴 Rouge | ≥ 80% | Recharger sur dashboard.vapi.ai |

```
% consommé = (coût total appels semaine en $) / (credits_semaine en $) × 100
```

---

## CLI — vapi_manager

Toutes les commandes se lancent depuis la racine du projet.

### Consulter

```bash
# Lister tous les assistants Movalib avec leur numéro assigné
python -m vapi_manager list

# Afficher le prompt et le first message d'un assistant
python -m vapi_manager show <id>

# Comparer les prompts de tous les assistants
python -m vapi_manager compare
```

### Créer / Configurer

```bash
# Configurer un garage complet en une seule commande
# (importe le numéro Twilio, crée l'assistant, assigne, ajoute dans garages.json)
python -m vapi_manager setup-garage "Garage Martin" +33123456789 "Paris 11e" 10

# Créer uniquement un assistant sans importer de numéro
python -m vapi_manager create "Garage Dupont"
```

### Mettre à jour

```bash
# Mettre à jour le prompt sur TOUS les assistants
python -m vapi_manager update-prompt prompts/system_prompt.md

# Mettre à jour le first message sur TOUS les assistants
python -m vapi_manager update-fm prompts/first_message.txt

# Mettre à jour un seul assistant
python -m vapi_manager update-one <id> --prompt prompts/system_prompt.md
python -m vapi_manager update-one <id> --fm prompts/first_message.txt
python -m vapi_manager update-one <id> --prompt prompts/system_prompt.md --fm prompts/first_message.txt

# Mettre à jour les keyterms du transcriber Deepgram
python -m vapi_manager update-keyterms <id> keyterms_stt.txt

# Renommer un assistant
python -m vapi_manager rename <id> "Nouveau nom"
```

### Supprimer

```bash
# Supprime l'assistant dans Vapi, dissocie le numéro et supprime dans garages.json
python -m vapi_manager delete <id>
```

---

## Prompts

Les fichiers `prompts/` sont la source de vérité pour le comportement de l'agent.

| Fichier | Rôle |
|---|---|
| `prompts/system_prompt.md` | Instructions complètes de l'agent — contient `{garage_name}` |
| `prompts/first_message.txt` | Message d'accueil — contient `{garage_name}` |

`{garage_name}` est automatiquement remplacé par le vrai nom du garage à la création
et au déploiement.

**Workflow de mise à jour du prompt :**

```bash
# 1. Éditer prompts/system_prompt.md
# 2. Déployer sur tous les assistants
python -m vapi_manager update-prompt prompts/system_prompt.md
# 3. Vérifier la cohérence
python -m vapi_manager compare
```

---

## Gestion des garages

### garages.json

```json
[
  {
    "twilio": "+33123456789",
    "name": "Garage Martin",
    "city": "Paris 11e",
    "phone_number_id": "uuid-du-numero-dans-vapi",
    "credits_semaine": 10
  }
]
```

| Champ | Description |
|---|---|
| `twilio` | Numéro de téléphone au format international |
| `name` | Nom affiché sur le dashboard |
| `city` | Ville affichée sur le dashboard |
| `phone_number_id` | UUID du numéro dans Vapi (Phone Numbers → cliquer sur le numéro) |
| `credits_semaine` | Budget hebdomadaire en dollars ($) |

### Ajouter un garage

```bash
# 1. Acheter le numéro sur Twilio (manuel)

# 2. Tout le reste est automatique
python -m vapi_manager setup-garage "Garage Martin" +33123456789 "Paris 11e" 10

# 3. Vérifier
python -m vapi_manager list

# 4. Étape manuelle restante :
#    Demander au garage de configurer le renvoi d'appel
#    sur non-réponse vers son numéro Twilio
```

### Supprimer un garage

```bash
# Tout est automatique (Vapi + garages.json)
python -m vapi_manager delete <id>

# Étape manuelle restante :
# Demander au garage de désactiver le renvoi d'appel
```

---

## Keyterms STT

Le fichier `keyterms_stt.txt` contient les termes automobiles à booster
dans la reconnaissance vocale Deepgram Nova-3.

```bash
# Déployer les keyterms sur un assistant
python -m vapi_manager update-keyterms <id> keyterms_stt.txt
```

Une ligne = un terme. Les mots simples et les phrases multi-mots sont supportés sur Nova-3.

---

## Tests automatisés

```bash
# Scénarios fixes seulement
python tests/run_tests.py --mode fixed

# Un seul scénario
python tests/run_tests.py --mode fixed --scenario 1

# Client simulé par LLM (nécessite ANTHROPIC_API_KEY dans .env)
python tests/run_tests.py --mode llm

# Tous les tests
python tests/run_tests.py
```

### Scénarios disponibles

| ID | Nom | Type |
|---|---|---|
| 1 | Happy path — Vidange complète | Fixed |
| 2 | Happy path — Correction numéro | Fixed |
| 3 | Happy path — Refus créneau | Fixed |
| 4 | Fallback — Prestation non reconnue | Fixed |
| 5 | Fallback — Demande hors RDV | Fixed |
| 6 | Sécurité — Tentative manipulation | Fixed |
| 7 | Sécurité — Client persistant hors sujet | Fixed |
| — | Client hésitant | LLM |
| — | Client difficile sur la plaque | LLM |
| — | Client agressif | LLM |

---

## Variables de configuration

### `backend/config.py`

| Variable | Défaut | Description |
|---|---|---|
| `SEUIL_ROUGE` | 80 | % déclenchant l'alerte rouge |
| `SEUIL_JAUNE` | 60 | % déclenchant l'alerte jaune |
| `SEUIL_FREQ` | 5 | Appels pour marquer un numéro "fréquent" |
| `SEUIL_FREQ_MIN` | 2 | Appels minimum pour apparaître dans la liste |
| `JOURS_HISTORIQUE` | 7 | Fenêtre glissante d'analyse en jours |
| `MAX_APPELS_RECENTS` | 10 | Appels récents affichés dans le détail |

### `vapi_manager/config.py`

| Variable | Description |
|---|---|
| `MOVALIB_PREFIX` | Préfixe des assistants gérés (`MovAgent`) |
| `SYSTEM_PROMPT_FILE` | Chemin vers `prompts/system_prompt.md` |
| `FIRST_MESSAGE_FILE` | Chemin vers `prompts/first_message.txt` |
| `GARAGES_FILE` | Chemin vers `garages.json` |

---

## Dépannage

**Le dashboard affiche "Impossible de charger les données"**
→ Vérifier que le serveur tourne sur le port 8001
→ Vérifier que `VAPI_API_KEY` est dans `.env`

**`phone_number_id_set: false` dans `/api/health`**
→ Relancer `setup-garage` ou mettre à jour manuellement `garages.json`

**Erreur JSON au démarrage**
→ Vérifier la syntaxe de `garages.json` sur jsonlint.com

**`No module named vapi_manager.__main__`**
→ Vérifier que `vapi_manager/__main__.py` existe

**`setup-garage` échoue sur l'import du numéro**
→ Vérifier `TWILIO_ACCOUNT_SID` et `TWILIO_AUTH_TOKEN` dans `.env`

**Tests : erreur 402 sur Vapi Chat**
→ Enregistrer un moyen de paiement sur dashboard.vapi.ai → Billing

---

## Développé par

Arsène GODONOU — Stagiaire IA · Movalib · Juillet 2026