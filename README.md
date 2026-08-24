# Dashboard Agent IA Téléphonique — Movalib

Dashboard de monitoring en temps réel des appels traités par l'agent IA vocal Movalib,
avec un outil CLI pour gérer les assistants Vapi depuis le terminal.

---

## Architecture générale

Le numéro Twilio de chaque garage n'a jamais d'assistant assigné directement dans Vapi.
À chaque appel entrant, Vapi consulte le **Server URL** du numéro qui :

1. Identifie le garage via le numéro appelé
2. Vérifie que le garage est actif (`actif: true` dans `garages.json`)
3. Vérifie que la période d'abonnement n'est pas expirée
4. Vérifie que le budget n'est pas épuisé
5. Si tout est OK → retourne l'`assistantId` → l'agent décroche
6. Si KO → retourne une erreur → messagerie vocale Twilio

Cette architecture permet de contrôler chaque appel sans modifier Vapi.

---

## Structure du projet

```
dashboard_movalib/
├── backend/
│   ├── main.py        ← Endpoints FastAPI + Server URL Vapi
│   ├── config.py      ← Variables de configuration
│   ├── vapi.py        ← Appels à l'API Vapi
│   └── analyse.py     ← Logique de calcul des statistiques
│
├── vapi_manager/
│   ├── main.py        ← Point d'entrée CLI
│   ├── config.py      ← Variables et clés API
│   ├── api.py         ← Appels HTTP vers Vapi
│   └── commands.py    ← Logique métier de chaque commande
│
├── prompts/
│   ├── system_prompt.md    ← Prompt système (source de vérité)
│   └── first_message.txt   ← First message (source de vérité)
│
├── tests/
│   └── run_tests.py        ← Tests automatisés
│
├── garages.json            ← Configuration des garages
├── keyterms_stt.txt        ← Termes automobiles pour Deepgram
├── dashboard_movalib_v3.html  ← Interface du dashboard
├── .env                    ← Clés API (ne jamais committer)
├── .env.example            ← Modèle du fichier .env
├── .gitignore
├── requirements.txt
└── README.md
```

---

## Installation

```bash
python -m venv venv

# Windows
venv\Scripts\activate

# Mac / Linux
source venv/bin/activate

pip install -r requirements.txt
cp .env.example .env
```

Renseigner dans `.env` :

```env
VAPI_API_KEY=votre_cle_api_vapi
TEMPLATE_ASSISTANT_ID=id_du_movagent_de_base
TWILIO_ACCOUNT_SID=ACxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx
TWILIO_AUTH_TOKEN=votre_auth_token_twilio
MOVALIB_API_KEY=votre_cle_api_movalib
SERVER_URL=https://votre-domaine/vapi/server-url
ASSISTANT_ID=id_assistant_pour_les_tests
ANTHROPIC_API_KEY=votre_cle_anthropic   # optionnel
```

> **SERVER_URL** : URL publique du backend FastAPI. En développement, utiliser ngrok.
> En production, déployer le backend sur un serveur cloud avec une URL fixe.

---

## Dashboard de monitoring

```bash
uvicorn backend.main:app --host 0.0.0.0 --port 8001 --reload
```

Ouvrir : `http://localhost:8001`

### Endpoints

| Endpoint | Description |
|---|---|
| `GET /` | Dashboard HTML |
| `POST /vapi/server-url` | Server URL appelé par Vapi à chaque appel entrant |
| `GET /api/garages` | Stats de tous les garages |
| `GET /api/garage/{twilio}` | Détail d'un garage |
| `GET /api/alerts` | Alertes actives |
| `GET /api/health` | Vérification de la configuration |
| `POST /api/check-budgets` | Vérifie budgets et expirations |
| `POST /api/garage/{twilio}/disable` | Désactive un garage via API |
| `POST /api/garage/{twilio}/enable` | Réactive un garage via API |
| `POST /api/garage/{twilio}/renouveler` | Renouvelle l'abonnement |
| `POST /api/garage/creer`              | Crée un nouveau garage (formulaire dashboard) |
| `POST /api/garage/{twilio}/supprimer` | Supprime un garage (bouton dashboard)         |

### Couleurs de la barre de crédits

| Couleur | Condition |
|---|---|
| Vert | < 60% du budget |
| Jaune | 60–79% |
| Rouge | ≥ 80% |

### Badge de statut

| Badge | Condition |
|---|---|
| Actif (vert) | Garage actif, période valide, budget < 80% |
| Attention (orange) | Période expire bientôt OU budget ≥ 80% |
| Inactif (rouge) | Garage désactivé OU période expirée OU budget ≥ 100% |

---

Le dashboard permet également de créer un nouveau garage via le bouton 
"+ Nouveau garage" et de supprimer un garage existant via le bouton 
"Supprimer" sur chaque carte.

## CLI — vapi_manager

### Consulter

```bash
python -m vapi_manager list
python -m vapi_manager show <id>
python -m vapi_manager compare
```

### Créer / Configurer

```bash
# Configure un garage complet en une seule commande
python -m vapi_manager setup-garage "Garage Martin" +33xxxxxxxxx 185 "Paris 11e" 20

# Crée uniquement un assistant sans numéro
python -m vapi_manager create "Garage Dupont" 185
```

### Mettre à jour

```bash
python -m vapi_manager update-prompt prompts/system_prompt.md
python -m vapi_manager update-fm prompts/first_message.txt
python -m vapi_manager update-one <id> --prompt prompts/system_prompt.md
python -m vapi_manager update-one <id> --fm prompts/first_message.txt
python -m vapi_manager update-keyterms <id> keyterms_stt.txt
python -m vapi_manager rename <id> "Nouveau nom"
```

### Activer / Désactiver

```bash
# Désactive un garage — les prochains appels tombent sur la messagerie vocale
python -m vapi_manager disable <id>

# Réactive un garage — les appels sont à nouveau acceptés
python -m vapi_manager enable <id>
```

> `disable` et `enable` modifient uniquement `garages.json` (champ `actif`). Pas encode utilisé dans cette version de code
> Aucune modification dans Vapi — le Server URL lit ce champ à chaque appel.

### Supprimer

```bash
python -m vapi_manager delete <id>
```

---

## Gestion des abonnements et budgets

### garages.json

```json
[
  {
    "twilio":          "+33xxxxxxxxx",
    "name":            "Garage Martin",
    "city":            "Paris 11e",
    "garage_id":       "185",
    "phone_number_id": "uuid-du-numero-dans-vapi",
    "assistant_id":    "uuid-de-l-assistant-dans-vapi",
    "credits":         20,
    "periode_debut":   "2026-08-01",
    "periode_fin":     "2026-08-14",
    "actif":           true
  }
]
```

| Champ | Description |
|---|---|
| `twilio` | Numéro au format international |
| `name` | Nom affiché sur le dashboard |
| `city` | Ville affichée sur le dashboard |
| `garage_id` | ID du garage dans l'API Movalib |
| `phone_number_id` | UUID du numéro dans Vapi |
| `assistant_id` | UUID de l'assistant dans Vapi |
| `credits` | Budget de la période en dollars ($) |
| `periode_debut` | Date de début de la période (YYYY-MM-DD) |
| `periode_fin` | Date de fin de la période (YYYY-MM-DD) |
| `actif` | true = agent opérationnel, false = agent désactivé |

### Ajouter un garage

```bash
# 1. Acheter le numéro sur Twilio (manuel)
# 2. Tout le reste est automatique
python -m vapi_manager setup-garage "Garage Martin" +33xxxxxxxxx 185 "Paris 11e" 20
# 3. Demander au garage de configurer le renvoi d'appel sur non-réponse
```

### Vérifier les budgets et expirations

```bash
# Windows PowerShell
Invoke-RestMethod -Uri "http://localhost:8001/api/check-budgets" -Method Post

# Mac / Linux
curl -X POST http://localhost:8001/api/check-budgets
```

Un garage est marqué `actif: false` automatiquement si :
- Son budget est épuisé (coût ≥ credits)
- Sa période est expirée (periode_fin < aujourd'hui)

### Renouveler un abonnement

```bash
# Windows PowerShell
Invoke-RestMethod -Uri "http://localhost:8001/api/garage/+33XXXXXXXXX/renouveler" -Method Post
```

Calcule automatiquement la nouvelle période (aujourd'hui + 14 jours),
remet `actif: true` et met à jour `garages.json`.
L'agent accepte à nouveau les appels immédiatement.

### Passer au mensuel

Changer dans `backend/config.py` :
```python
DUREE_PERIODE_JOURS = 14  # → 30 pour mensuel
```
Nécessite aussi un upgrade du plan Vapi pour l'historique.

---

## IPs statiques Vapi

Chaque assistant est créé avec `staticIpAddressesEnabled: true`.
Le bloc CIDR suivant doit être whitelisté côté API Movalib (CloudFront) :

```
167.150.224.0/23
```

> **Attention :** Ne jamais cliquer "Enregistrer" dans le dashboard Vapi sur un assistant
> existant sans raison — cela désactive `staticIpAddressesEnabled` et bloque les tool calls.

---

## Prompts

| Fichier | Rôle |
|---|---|
| `prompts/system_prompt.md` | Instructions de l'agent — contient `{garage_name}` et `{garage_id}` |
| `prompts/first_message.txt` | Message d'accueil — contient `{garage_name}` |

```bash
python -m vapi_manager update-prompt prompts/system_prompt.md
python -m vapi_manager compare
```

---

## Variables de configuration

### `.env`

| Variable | Description |
|---|---|
| `VAPI_API_KEY` | Clé API Vapi |
| `TEMPLATE_ASSISTANT_ID` | ID de l'assistant modèle |
| `TWILIO_ACCOUNT_SID` | Account SID Twilio |
| `TWILIO_AUTH_TOKEN` | Auth Token Twilio |
| `MOVALIB_API_KEY` | Clé API Movalib |
| `SERVER_URL` | URL publique du backend FastAPI + `/vapi/server-url` |
| `ASSISTANT_ID` | ID assistant pour les tests automatisés |
| `ANTHROPIC_API_KEY` | Clé Anthropic (optionnel, tests LLM) |

### `backend/config.py`

| Variable | Défaut | Description |
|---|---|---|
| `DUREE_PERIODE_JOURS` | 14 | Durée d'un abonnement — changer à 30 pour mensuel |
| `CREDITS_DEFAUT` | 20 | Budget par défaut |
| `SEUIL_ROUGE` | 80 | % déclenchant l'alerte rouge |
| `SEUIL_JAUNE` | 60 | % déclenchant l'alerte jaune |
| `JOURS_HISTORIQUE` | 7 | Fenêtre glissante par défaut |
| `MAX_APPELS_RECENTS` | 10 | Appels récents affichés dans le détail |

---

## Dépannage

**L'agent ne décroche pas**
→ Vérifier que `actif: true` dans `garages.json`
→ Vérifier que `periode_fin` n'est pas dépassée
→ Vérifier que le budget n'est pas épuisé
→ Vérifier que le Server URL est bien configuré sur le numéro dans Vapi

**Tool calls bloqués par l'API Movalib**
→ Vérifier que `167.150.224.0/23` est whitelisté dans CloudFront

**Le dashboard n'affiche pas les appels du jour**
→ Vérifier que `phone_number_id` dans `garages.json` correspond bien
   au numéro actuel dans Vapi (il peut changer si le numéro est supprimé/réimporté)

**Erreur 400 sur la période sélectionnée**
→ Le plan Vapi couvre uniquement les 14 derniers jours

**`setup-garage` échoue**
→ Vérifier `TWILIO_ACCOUNT_SID`, `TWILIO_AUTH_TOKEN` et `SERVER_URL` dans `.env`

---

## Développé par

Arsène GODONOU — Stagiaire IA · Movalib · Août 2026