"""
commands.py — Logique métier de chaque commande vapi_manager
=============================================================
Nouvelle architecture : le numéro Twilio n'a jamais d'assistant assigné.
Le Server URL du numéro retourne dynamiquement l'assistant à utiliser
à chaque appel, après vérification du budget et de la période.
"""

import os
import sys
import json
from datetime import date, timedelta

from vapi_manager.config import (
    VAPI_API_KEY, TEMPLATE_ASSISTANT_ID,
    MOVALIB_PREFIX, GARAGES_FILE,
    TWILIO_ACCOUNT_SID, TWILIO_AUTH_TOKEN,
    MOVALIB_API_KEY, SERVER_URL,
    DUREE_PERIODE_JOURS, CREDITS_DEFAUT,
    load_default_prompt, load_default_first_message,
)
from vapi_manager.api import (
    get_all_assistants, get_movalib_assistants, get_assistant,
    create_assistant, update_assistant, delete_assistant, delete_phone_number,
    import_twilio_number, assign_assistant_to_number,
    update_keyterms, get_all_phone_numbers,
    update_assistant_phone_number,
)


# ══════════════════════════════════════════════════════
# HELPERS INTERNES
# ══════════════════════════════════════════════════════

def _check_vapi():
    if not VAPI_API_KEY:
        print("VAPI_API_KEY manquante dans .env")
        sys.exit(1)


def _inject(texte: str, garage_name: str, garage_id: str = "") -> str:
    """Remplace {garage_name} et {garage_id} par les vraies valeurs."""
    texte = texte.replace("{garage_name}", garage_name)
    texte = texte.replace("{garage_id}", garage_id)
    return texte


def _charger_fichier(chemin: str) -> str:
    if not os.path.exists(chemin):
        print(f"Fichier introuvable : {chemin}")
        sys.exit(1)
    with open(chemin, "r", encoding="utf-8") as f:
        return f.read()


def _get_system_prompt(assistant: dict) -> str:
    model = assistant.get("model", {}) or {}
    messages = model.get("messages", []) or []
    for m in messages:
        if m.get("role") == "system":
            return m.get("content", "")
    return ""


def _extract_garage_name(assistant: dict) -> str:
    name = assistant.get("name", "")
    return name.replace(f"{MOVALIB_PREFIX}_", "").replace("_", " ")


def _build_model_with_prompt(template: dict, prompt: str) -> dict:
    model = dict(template.get("model", {}))
    messages = list(model.get("messages", []))
    updated = False
    for i, m in enumerate(messages):
        if m.get("role") == "system":
            messages[i] = {**m, "content": prompt}
            updated = True
            break
    if not updated:
        messages.insert(0, {"role": "system", "content": prompt})
    model["messages"] = messages
    return model


def _confirmer(question: str) -> bool:
    rep = input(f"{question} (oui/non) : ").strip().lower()
    return rep == "oui"


def _charger_garages() -> list:
    try:
        with open(GARAGES_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    except FileNotFoundError:
        return []


def _sauvegarder_garages(garages: list):
    with open(GARAGES_FILE, "w", encoding="utf-8") as f:
        json.dump(garages, f, ensure_ascii=False, indent=2)


def load_default_prompt() -> str:
    from vapi_manager.config import SYSTEM_PROMPT_FILE
    return _charger_fichier(SYSTEM_PROMPT_FILE)


def load_default_first_message() -> str:
    from vapi_manager.config import FIRST_MESSAGE_FILE
    return _charger_fichier(FIRST_MESSAGE_FILE)


# ══════════════════════════════════════════════════════
# COMMANDES
# ══════════════════════════════════════════════════════

def cmd_list():
    """Liste tous les assistants Movalib avec leur numéro et statut."""
    _check_vapi()
    print("\nAssistants Movalib\n")
    assistants = get_movalib_assistants()

    if not assistants:
        print(f"  Aucun assistant trouve avec le prefixe '{MOVALIB_PREFIX}'.\n")
        return

    # Mapping assistantId -> numéro depuis les phone numbers Vapi
    try:
        phone_numbers = get_all_phone_numbers()
        assistant_to_number = {
            pn.get("assistantId"): pn.get("number", "-")
            for pn in phone_numbers if pn.get("assistantId")
        }
    except Exception:
        assistant_to_number = {}

    # Mapping depuis garages.json
    garages = _charger_garages()
    id_to_garage = {g.get("assistant_id"): g for g in garages if g.get("assistant_id")}

    for a in assistants:
        aid    = a.get("id", "-")
        model  = a.get("model", {})
        voice  = a.get("voice", {})
        trans  = a.get("transcriber", {})
        garage = id_to_garage.get(aid, {})
        numero = garage.get("twilio", assistant_to_number.get(aid, "Aucun numero"))
        actif  = garage.get("actif", True)
        statut = "Actif" if actif else "Inactif"

        print(f"  {'-' * 55}")
        print(f"  Nom       : {a.get('name', '-')}")
        print(f"  ID        : {aid}")
        print(f"  Statut    : {statut}")
        print(f"  Numero    : {numero}")
        print(f"  LLM       : {model.get('provider','-')} / {model.get('model','-')}")
        print(f"  Voix      : {voice.get('provider','-')} / {voice.get('voiceId','-')}")
        print(f"  STT       : {trans.get('provider','-')} / {trans.get('model','-')} [{trans.get('language','-')}]")
        print(f"  Prompt    : {len(_get_system_prompt(a))} caracteres")
        print(f"  First msg : {len(a.get('firstMessage',''))} caracteres")

    print(f"\n  Total : {len(assistants)} assistant(s)\n")


def cmd_show(assistant_id: str):
    """Affiche le prompt et le first message d'un assistant."""
    _check_vapi()
    a = get_assistant(assistant_id)
    print(f"\n  Nom       : {a.get('name')}")
    print(f"  ID        : {a.get('id')}")
    print(f"\n--- PROMPT ---\n{_get_system_prompt(a)}")
    print(f"\n--- FIRST MESSAGE ---\n{a.get('firstMessage','')}\n")


def cmd_update_prompt(fichier: str):
    """Met à jour le prompt sur TOUS les assistants Movalib."""
    _check_vapi()
    template = _charger_fichier(fichier)
    assistants = get_movalib_assistants()
    print(f"\nMise a jour du prompt sur {len(assistants)} assistant(s)...\n")

    for a in assistants:
        garage_name = _extract_garage_name(a)
        garages     = _charger_garages()
        garage      = next((g for g in garages if g.get("name") == garage_name), {})
        garage_id   = garage.get("garage_id", "")
        prompt      = _inject(template, garage_name, garage_id)
        model       = _build_model_with_prompt(a, prompt)
        update_assistant(a["id"], {"model": model})
        print(f"  {a.get('name')} - OK")

    print(f"\nPrompt deploye sur {len(assistants)} assistant(s).\n")


def cmd_update_first_message(fichier: str):
    """Met à jour le first message sur TOUS les assistants Movalib."""
    _check_vapi()
    template   = _charger_fichier(fichier)
    assistants = get_movalib_assistants()
    print(f"\nMise a jour du first message sur {len(assistants)} assistant(s)...\n")

    for a in assistants:
        garage_name = _extract_garage_name(a)
        fm          = _inject(template, garage_name)
        update_assistant(a["id"], {"firstMessage": fm})
        print(f"  {a.get('name')} - OK")

    print(f"\nFirst message deploye sur {len(assistants)} assistant(s).\n")


def cmd_update_one(assistant_id: str, fichier_prompt: str = None, fichier_fm: str = None):
    """Met à jour le prompt et/ou le first message d'un seul assistant."""
    _check_vapi()
    a           = get_assistant(assistant_id)
    garage_name = _extract_garage_name(a)
    garages     = _charger_garages()
    garage      = next((g for g in garages if g.get("name") == garage_name), {})
    garage_id   = garage.get("garage_id", "")
    payload     = {}

    if fichier_prompt:
        template = _charger_fichier(fichier_prompt)
        prompt   = _inject(template, garage_name, garage_id)
        payload["model"] = _build_model_with_prompt(a, prompt)

    if fichier_fm:
        template        = _charger_fichier(fichier_fm)
        payload["firstMessage"] = _inject(template, garage_name)

    update_assistant(assistant_id, payload)
    print(f"\nAssistant {a.get('name')} mis a jour.\n")


def cmd_create(garage_name: str, garage_id: str):
    """
    Cree un assistant depuis le template.
    N'importe pas de numero — utiliser setup-garage pour un garage complet.
    """
    _check_vapi()
    if not TEMPLATE_ASSISTANT_ID:
        print("TEMPLATE_ASSISTANT_ID manquant dans .env")
        sys.exit(1)

    nom_assistant = f"{MOVALIB_PREFIX}_{garage_name.replace(' ', '_')}"
    template      = get_assistant(TEMPLATE_ASSISTANT_ID)
    prompt        = _inject(load_default_prompt(), garage_name, garage_id)
    fm            = _inject(load_default_first_message(), garage_name)

    model_payload = _build_model_with_prompt(template, prompt)

    payload = {
        "name":                  nom_assistant,
        "model":                 model_payload,
        "voice":                 template.get("voice", {}),
        "transcriber":           template.get("transcriber", {}),
        "firstMessage":          fm,
        "backgroundSound":       template.get("backgroundSound", {}),
        "silenceTimeoutSeconds": template.get("silenceTimeoutSeconds", 10),
        "maxDurationSeconds":    template.get("maxDurationSeconds", 600),
        "endCallPhrases":        template.get("endCallPhrases", []),
        "endCallMessage":        template.get("endCallMessage", ""),
        "voicemailMessage":      template.get("voicemailMessage", ""),
        "hooks":                 template.get("hooks", []),
        "server": {
            "staticIpAddressesEnabled": True
        },
    }

    nouvel       = create_assistant(payload)
    assistant_id = nouvel.get("id", "")

    print(f"\nAssistant cree.")
    print(f"   Nom          : {nouvel.get('name')}")
    print(f"   ID           : {assistant_id}")
    print(f"   Static IPs   : 167.150.224.0/23")
    print(f"\nEtapes suivantes :")
    print(f"   1. Importer un numero Twilio et configurer le Server URL")
    print(f"   2. Ajouter le garage dans garages.json\n")


def cmd_setup_garage(
    garage_name: str,
    twilio_number: str,
    garage_id: str,
    city: str = "",
    credits_semaine: int = 10,
):
    """
    Configure un nouveau garage en une seule commande :
      1. Importe le numéro Twilio dans Vapi
      2. Crée l'assistant depuis le template
      3. Assigne l'assistant au numéro
      4. Ajoute le garage dans garages.json

    Les credentials Twilio sont lus depuis le .env :
        TWILIO_ACCOUNT_SID et TWILIO_AUTH_TOKEN
    """
    _check_vapi()
    if not TEMPLATE_ASSISTANT_ID:
        print("TEMPLATE_ASSISTANT_ID manquant dans .env")
        sys.exit(1)
    if not TWILIO_ACCOUNT_SID or not TWILIO_AUTH_TOKEN:
        print("TWILIO_ACCOUNT_SID ou TWILIO_AUTH_TOKEN manquant dans .env")
        sys.exit(1)

    nom_assistant = f"{garage_name}"

    print(f"\nConfiguration du garage : {garage_name}")
    print(f"   Numero Twilio  : {twilio_number}")
    print(f"   Nom assistant  : {nom_assistant}")
    print(f"   Garage ID      : {garage_id}")
    print(f"   Ville          : {city or '-'}")
    print(f"   Budget periode : ${credits_semaine}\n")

    # Vérifier qu'un assistant avec ce nom n'existe pas déjà
    assistants = get_movalib_assistants()
    if any(a.get("name") == nom_assistant for a in assistants):
        print(f"Un assistant nommé '{nom_assistant}' existe déjà.")
        print(f"   Lancer 'python -m vapi_manager list' pour voir tous les assistants.")
        return

    if not _confirmer("Confirmer la configuration complète ?"):
        print("Annulé.\n")
        return

    # ── Étape 1 - Importer le numéro Twilio dans Vapi ──
    print(f"\n  [1/4] Import du numéro Twilio dans Vapi...")
    try:
        phone = import_twilio_number(
            twilio_number=twilio_number,
            twilio_account_sid=TWILIO_ACCOUNT_SID,
            twilio_auth_token=TWILIO_AUTH_TOKEN,
            label=garage_name,
        )
        phone_number_id = phone.get("id", "")
        print(f"  Numéro importé - ID : {phone_number_id}")
    except Exception as e:
        print(f"  Erreur import numéro : {e}")
        return

    # ── Étape 2 - Créer l'assistant depuis le template ──
    print(f"\n  [2/4] Création de l'assistant...")
    try:
        template       = get_assistant(TEMPLATE_ASSISTANT_ID)
        prompt         = _inject(load_default_prompt(), garage_name, garage_id)
        fm             = _inject(load_default_first_message(), garage_name)
        model_payload = _build_model_with_prompt(template, prompt)

        payload = {
            "name":                  nom_assistant,
            "model":                 model_payload,
            "voice":                 template.get("voice", {}),
            "transcriber":           template.get("transcriber", {}),
            "firstMessage":          fm,
            "backgroundSound":       template.get("backgroundSound", "off"),
            "silenceTimeoutSeconds": template.get("silenceTimeoutSeconds", 10),
            "maxDurationSeconds":    template.get("maxDurationSeconds", 600),
            "endCallPhrases":        template.get("endCallPhrases", []),
            "endCallMessage":        template.get("endCallMessage", ""),
            "hooks":                 template.get("hooks", []),
            "server": {
                "staticIpAddressesEnabled": True
            },
        }
        nouvel = create_assistant(payload)
        assistant_id = nouvel.get("id", "")
        print(f"  Assistant cree - ID : {assistant_id}")
    except Exception as e:
        print(f"  Erreur création assistant : {e}")
        return

    # ── Étape 3 - Assigner l'assistant au numéro ──
    print(f"\n  [3/4] Assignation de l'assistant au numéro...")
    try:
        assign_assistant_to_number(phone_number_id, assistant_id)
        print(f"  Assistant assigné au numéro")
    except Exception as e:
        print(f"  Erreur assignation : {e}")
        return

    # ── Étape 4 - Ajouter dans garages.json ──
    print(f"\n  [4/4] Ajout dans garages.json...")
    try:
        garages = _charger_garages()
        aujourd_hui  = date.today()
        garages.append({
            "twilio":          twilio_number,
            "name":            garage_name,
            "city":            city,
            "garage_id":       garage_id,
            "phone_number_id": phone_number_id,
            "assistant_id":    assistant_id,
            "credits":         credits_semaine,
            "periode_debut":   aujourd_hui.isoformat(),
            "periode_fin":     (aujourd_hui + timedelta(days=DUREE_PERIODE_JOURS)).isoformat(),
            "actif":           True,
        })
        _sauvegarder_garages(garages)
        print(f"  Garage ajoute dans garages.json")
    except Exception as e:
        print(f"  Erreur mise a jour garages.json : {e}")
        return

    print(f"""
{'-'*55}
Garage configure avec succes !

   Garage          : {garage_name}
   Numero          : {twilio_number}
   Assistant ID    : {assistant_id}
   Phone Number ID : {phone_number_id}
   Garage ID       : {garage_id}
   Static IPs      : 167.150.224.0/23
{'-'*55}

Etape manuelle restante :
   Demander au garage de configurer le renvoi d'appel
   sur non-reponse vers {twilio_number} cote operateur.
""")


def cmd_disable(assistant_id: str):
    """
    Desactive un garage en mettant actif=false dans garages.json.
    Le Server URL refusera les prochains appels entrants.
    L'assistant reste configure dans Vapi.
    """
    _check_vapi()
    a      = get_assistant(assistant_id)
    garages = _charger_garages()
    garage_name = _extract_garage_name(a)
    idx    = next((i for i, g in enumerate(garages) if g.get("name") == garage_name), None)

    if idx is None:
        print(f"Garage '{garage_name}' non trouve dans garages.json.")
        return

    print(f"\nDesactivation de : {a.get('name')}")
    print(f"   Numero : {garages[idx].get('twilio', '-')}")

    if not _confirmer("Confirmer la desactivation ?"):
        print("Annule.\n")
        return

    garages[idx]["actif"] = False
    _sauvegarder_garages(garages)
    print(f"\nGarage desactive. Les prochains appels seront refuses par le Server URL.")
    print(f"Pour reactivet : python -m vapi_manager enable {assistant_id}\n")


def cmd_enable(assistant_id: str):
    """
    Reactive un garage en mettant actif=true dans garages.json.
    Le Server URL acceptera à nouveau les appels entrants.
    """
    _check_vapi()
    a           = get_assistant(assistant_id)
    garages     = _charger_garages()
    garage_name = _extract_garage_name(a)
    idx         = next((i for i, g in enumerate(garages) if g.get("name") == garage_name), None)

    if idx is None:
        print(f"Garage '{garage_name}' non trouve dans garages.json.")
        return

    print(f"\nReactivation de : {a.get('name')}")
    print(f"   Numero : {garages[idx].get('twilio', '-')}")

    if not _confirmer("Confirmer la reactivation ?"):
        print("Annule.\n")
        return

    garages[idx]["actif"] = True
    _sauvegarder_garages(garages)
    print(f"\nGarage reactive. Les prochains appels seront acceptes.\n")


def cmd_rename(assistant_id: str, nouveau_nom: str):
    """Renomme un assistant."""
    _check_vapi()
    a = get_assistant(assistant_id)
    print(f"\nRenommer : {a.get('name')} -> {nouveau_nom}")

    if not _confirmer("Confirmer ?"):
        print("Annule.\n")
        return

    update_assistant(assistant_id, {"name": nouveau_nom})
    print(f"Assistant renomme.\n")


def cmd_delete(assistant_id: str):
    """
    Supprime définitivement un assistant après double confirmation.
    - Dissocie l'assistant du numéro Twilio dans Vapi
    - Supprime l'assistant dans Vapi
    - Supprime le numéro associé dans Vapi
    - Supprime le garage dans garages.json
    """
    _check_vapi()
    a = get_assistant(assistant_id)

    print(f"\nSuppression définitive de : {a.get('name')} ({assistant_id})")
    print("  Cette action est irréversible.\n")

    if not _confirmer("Confirmer la suppression ?"):
        print("Annulé.\n")
        return

    try:
        phone_numbers = get_all_phone_numbers()
        phone_number_id = next((pn.get("id", "-") for pn in phone_numbers if pn.get("assistantId") == assistant_id),"-")
    except Exception:
        phone_number_id = ""

    # ── Étape 1 - Dissocier l'assistant du numéro dans Vapi ──
    try:
        phone_numbers = get_all_phone_numbers()
        for pn in phone_numbers:
            if pn.get("assistantId") == assistant_id:
                update_assistant_phone_number(pn["id"], None)
                print(f"  Numéro {pn.get('number')} dissocié de l'assistant")
                break
    except Exception as e:
        print(f"  Impossible de dissocier le numéro : {e}")

    # ── Étape 2 - Supprimer l'assistant dans Vapi ──
    try:
        delete_assistant(assistant_id)
        print(f"  Assistant supprimé dans Vapi")
    except Exception as e:
        print(f"  Erreur suppression de l'assistant Vapi : {e}")
        return

    # ── Étape 3 - Supprimer le numéro associé dans Vapi ──
    try:
        delete_phone_number(phone_number_id)
        print(f"  Numéro associé supprimé dans Vapi")
    except Exception as e:
        print(f"  Erreur suppression du numéro de téléphone associé dans Vapi : {e}")
        return

    # ── Étape 4 - Supprimer le garage dans garages.json ──
    try:
        import json
        with open(GARAGES_FILE, "r", encoding="utf-8") as f:
            garages = json.load(f)

        avant = len(garages)
        # On cherche le garage qui correspond à cet assistant
        # via le nom de l'assistant -> nom du garage
        garage_name = a.get("name", "").replace(f"{MOVALIB_PREFIX}_", "").replace("_", " ")
        garages = [g for g in garages if g.get("name") != garage_name]

        if len(garages) < avant:
            with open(GARAGES_FILE, "w", encoding="utf-8") as f:
                json.dump(garages, f, ensure_ascii=False, indent=2)
            print(f"  Garage '{garage_name}' supprimé de garages.json")
        else:
            print(f"  Garage non trouvé dans garages.json - suppression manuelle peut-être nécessaire")
    except Exception as e:
        print(f"  Erreur mise à jour garages.json : {e}")

    print(f"\nSuppression complète terminée.\n")


def cmd_update_keyterms(assistant_id: str, fichier: str):
    """Met à jour les keyterms du transcriber depuis un fichier texte."""
    _check_vapi()
    if not os.path.exists(fichier):
        print(f"Fichier introuvable : {fichier}")
        sys.exit(1)

    with open(fichier, "r", encoding="utf-8") as f:
        lignes = [l.strip() for l in f.readlines()]

    keyterms = [l for l in lignes if l and not l.startswith("---")]

    a = get_assistant(assistant_id)
    print(f"\nMise a jour des keyterms pour : {a.get('name')}")
    print(f"   {len(keyterms)} keyterms depuis : {fichier}\n")

    if not _confirmer("Confirmer ?"):
        print("Annule.\n")
        return

    update_keyterms(assistant_id, keyterms)
    print(f"Keyterms mis a jour.\n")


def cmd_compare():
    """Compare les prompts de tous les assistants Movalib."""
    _check_vapi()
    print("\nComparaison des prompts Movalib\n")
    assistants = get_movalib_assistants()

    if not assistants:
        print(f"  Aucun assistant trouve.\n")
        return

    prompts    = {a.get("name"): _get_system_prompt(a) for a in assistants}
    valeurs    = list(prompts.values())
    identiques = len(set(valeurs)) == 1

    for nom, prompt in prompts.items():
        print(f"  {nom} : {len(prompt)} caracteres")

    print()
    if identiques:
        print("  Tous les assistants ont le meme prompt.\n")
    else:
        print("  Les assistants ont des prompts differents.")
        print("  Lance 'update-prompt <fichier>' pour les resynchroniser.\n")