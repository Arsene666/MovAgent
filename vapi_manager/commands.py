"""
commands.py - Logique métier de chaque commande
================================================
Chaque fonction correspond à une commande CLI.
Aucun appel HTTP direct ici - tout passe par api.py.
"""

import os
import sys
from vapi_manager.config import (
    VAPI_API_KEY, TEMPLATE_ASSISTANT_ID,
    MOVALIB_PREFIX, GARAGES_FILE,
    TWILIO_ACCOUNT_SID, TWILIO_AUTH_TOKEN,
    load_default_prompt, load_default_first_message,
)
from vapi_manager.api import (
    get_all_assistants, get_movalib_assistants, get_assistant,
    create_assistant, update_assistant, delete_assistant,
    import_twilio_number, assign_assistant_to_number,
    update_keyterms, get_all_phone_numbers,
    update_assistant_phone_number,
)


# ══════════════════════════════════════════════════════
# UTILITAIRES INTERNES
# ══════════════════════════════════════════════════════

def _inject(texte: str, garage_name: str, garage_id: str = "") -> str:
    """Remplace {garage_name} par le vrai nom du garage."""
    texte = texte.replace("{garage_name}", garage_name)
    texte = texte.replace("{garage_id}", garage_id)
    return texte 


def _extract_garage_name(assistant: dict) -> str:
    """
    Extrait le nom du garage depuis le nom de l'assistant.
    Ex : "MovAgent_Garage_Martin" -> "Garage Martin"
    """
    nom = assistant.get("name", "le garage")
    nom = nom.replace(f"{MOVALIB_PREFIX}_", "", 1)
    return nom.replace("_", " ")


def _get_system_prompt(assistant: dict) -> str:
    """Extrait le system prompt d'un assistant."""
    messages = assistant.get("model", {}).get("messages", [])
    for msg in messages:
        if msg.get("role") == "system":
            return msg.get("content", "")
    return ""


def _build_model_with_prompt(assistant: dict, nouveau_prompt: str) -> dict:
    """Reconstruit le champ model avec le nouveau system prompt."""
    model = assistant.get("model", {})
    messages = model.get("messages", [])
    nouvelles = []
    remplace = False
    for msg in messages:
        if msg.get("role") == "system":
            nouvelles.append({"role": "system", "content": nouveau_prompt})
            remplace = True
        else:
            nouvelles.append(msg)
    if not remplace:
        nouvelles.insert(0, {"role": "system", "content": nouveau_prompt})
    return {**model, "messages": nouvelles}




def _inject_tools_post(template: dict, garage_id: str) -> list:
    import json
    tools_raw = json.dumps(template.get("model", {}).get("tools", []))
    tools = json.loads(tools_raw)
    print(f"   Nombre de tools : {len(tools)}")
    for tool in tools:
        server = tool.get("server", {})
        method = server.get("method", "GET").upper()
        print(f"   Tool : {tool.get('function', {}).get('name')} - methode : {method}")
        if method == "POST":
            if "url" in server:
                server["url"] = server["url"].replace("{{garageId}}", garage_id)
                print(f"   URL injectee : {server['url']}")
    return tools

def _confirmer(question: str) -> bool:
    """Demande une confirmation à l'utilisateur."""
    rep = input(f"{question} (oui/non) : ").strip().lower()
    return rep == "oui"


def _check_vapi():
    if not VAPI_API_KEY:
        print("VAPI_API_KEY manquante dans .env")
        sys.exit(1)



def _charger_fichier(chemin: str) -> str:
    if not os.path.exists(chemin):
        print(f"Fichier introuvable : {chemin}")
        sys.exit(1)
    with open(chemin, "r", encoding="utf-8") as f:
        return f.read()


# ══════════════════════════════════════════════════════
# COMMANDES
# ══════════════════════════════════════════════════════

def cmd_list():
    """Liste tous les assistants Movalib avec leurs informations clés."""
    _check_vapi()
    print("\nAssistants Movalib\n")
    assistants = get_movalib_assistants()

    if not assistants:
        print(f"  Aucun assistant trouvé avec le préfixe '{MOVALIB_PREFIX}'.\n")
        return

    # Mapping assistantId -> numéro Twilio
    try:
        phone_numbers = get_all_phone_numbers()
        assistant_to_number = {
            pn.get("assistantId"): pn.get("number", "-")
            for pn in phone_numbers
            if pn.get("assistantId")
        }
    except Exception:
        assistant_to_number = {}

    for a in assistants:
        model = a.get("model", {})
        voice = a.get("voice", {})
        trans = a.get("transcriber", {})
        numero = assistant_to_number.get(a.get("id"), "Aucun numéro assigné")
        print(f"  {'─' * 55}")
        print(f"  Nom       : {a.get('name', '-')}")
        print(f"  ID        : {a.get('id', '-')}")
        print(f"  Numéro    : {numero}")
        print(f"  LLM       : {model.get('provider','-')} / {model.get('model','-')}")
        print(f"  Voix      : {voice.get('provider','-')} / {voice.get('voiceId','-')}")
        print(f"  STT       : {trans.get('provider','-')} / {trans.get('model','-')} [{trans.get('language','-')}]")
        print(f"  Prompt    : {len(_get_system_prompt(a))} caractères")
        print(f"  First msg : {len(a.get('firstMessage',''))} caractères")

    print(f"\n  Total : {len(assistants)} assistant(s)\n")


def cmd_show(assistant_id: str):
    """Affiche le prompt complet et le first message d'un assistant."""
    _check_vapi()
    print(f"\nAssistant {assistant_id}\n")
    a = get_assistant(assistant_id)

    print(f"Nom : {a.get('name','-')}")
    print(f"ID  : {a.get('id','-')}")
    print(f"\n{'─'*55}\nFIRST MESSAGE\n{'─'*55}")
    print(a.get("firstMessage", "-"))
    print(f"\n{'─'*55}\nSYSTEM PROMPT\n{'─'*55}")
    print(_get_system_prompt(a))
    print()


def cmd_update_prompt(fichier: str, assistant_id: str = None):
    """
    Met à jour le system prompt depuis un fichier.
    {garage_name} dans le fichier est remplacé par le nom réel de chaque garage.
    Si assistant_id est fourni, met à jour uniquement cet assistant.
    """
    _check_vapi()
    template = _charger_fichier(fichier)
    assistants = [get_assistant(assistant_id)] if assistant_id else get_movalib_assistants()

    if not assistants:
        print("Aucun assistant Movalib trouvé.\n")
        return

    print(f"\n📝  Mise à jour du prompt depuis : {fichier}")
    print(f"   {len(template)} caractères · {len(assistants)} assistant(s)\n")
    for a in assistants:
        print(f"   - {a.get('name')} ({a.get('id')})")

    if not _confirmer("\nConfirmer ?"):
        print("Annulé.\n")
        return

    for a in assistants:
        try:
            prompt = _inject(template, _extract_garage_name(a))
            update_assistant(a["id"], {"model": _build_model_with_prompt(a, prompt)})
            print(f"  {a.get('name')} - prompt mis à jour")
        except Exception as e:
            print(f"  {a.get('name')} - erreur : {e}")
    print()


def cmd_update_first_message(fichier: str, assistant_id: str = None):
    """
    Met à jour le first message depuis un fichier.
    {garage_name} dans le fichier est remplacé par le nom réel de chaque garage.
    """
    _check_vapi()
    template = _charger_fichier(fichier)
    assistants = [get_assistant(assistant_id)] if assistant_id else get_movalib_assistants()

    if not assistants:
        print("Aucun assistant Movalib trouvé.\n")
        return

    print(f"\n📝  Mise à jour du first message depuis : {fichier}")
    print(f"   {len(assistants)} assistant(s)\n")

    if not _confirmer("Confirmer ?"):
        print("Annulé.\n")
        return

    for a in assistants:
        try:
            fm = _inject(template, _extract_garage_name(a))
            update_assistant(a["id"], {"firstMessage": fm})
            print(f"  {a.get('name')} - first message mis à jour")
        except Exception as e:
            print(f"  {a.get('name')} - erreur : {e}")
    print()


def cmd_update_one(assistant_id: str, fichier_prompt: str = None, fichier_fm: str = None):
    """Met à jour le prompt et/ou le first message d'un seul assistant."""
    _check_vapi()
    a = get_assistant(assistant_id)
    garage_name = _extract_garage_name(a)

    print(f"\nMise à jour de : {a.get('name')} ({assistant_id})\n")

    if fichier_prompt:
        template = _charger_fichier(fichier_prompt)
        prompt   = _inject(template, garage_name)
        update_assistant(assistant_id, {"model": _build_model_with_prompt(a, prompt)})
        print(f"  Prompt mis à jour ({len(prompt)} caractères)")

    if fichier_fm:
        template = _charger_fichier(fichier_fm)
        fm       = _inject(template, garage_name)
        update_assistant(assistant_id, {"firstMessage": fm})
        print(f"  First message mis à jour")

    print()


def cmd_create(garage_name: str, garage_id: str):
    """
    Crée un nouvel assistant pour un garage.
    Le nom du garage passé en paramètre est utilisé tel quel.
    L'assistant sera nommé : MovAgent_<garage_name>
    """
    _check_vapi()
    if not TEMPLATE_ASSISTANT_ID:
        print("TEMPLATE_ASSISTANT_ID manquant dans .env")
        print("   Ajoute : TEMPLATE_ASSISTANT_ID=id_de_ton_movagent_de_base")
        sys.exit(1)

    nom_assistant = f"{MOVALIB_PREFIX}_{garage_name.replace(' ', '_')}"

    print(f"\nCréation d'un nouvel assistant")
    print(f"   Nom du garage    : {garage_name}")
    print(f"   Nom assistant    : {nom_assistant}")
    print(f"   Template utilisé : {TEMPLATE_ASSISTANT_ID}\n")

    if not _confirmer("Confirmer ?"):
        print("Annulé.\n")
        return

    template = get_assistant(TEMPLATE_ASSISTANT_ID)
    prompt   = _inject(load_default_prompt(), garage_name, garage_id)
    fm       = _inject(load_default_first_message(), garage_name)

    model_payload = _build_model_with_prompt(template, prompt)
    tools_post    = _inject_tools_post(template, garage_id)
    if tools_post:
        model_payload["tools"] = tools_post

    payload = {
        "name":                  nom_assistant,
        "model":                 model_payload,
        "voice":                 template.get("voice", {}),
        "transcriber":           template.get("transcriber", {}),
        "firstMessage":          fm,
        "silenceTimeoutSeconds": template.get("silenceTimeoutSeconds", 10),
        "maxDurationSeconds":    template.get("maxDurationSeconds", 600),
        "endCallPhrases":        template.get("endCallPhrases", []),
        "endCallMessage":        template.get("endCallMessage", ""),
        "voicemailMessage":      template.get("voicemailMessage", ""),
        "server": {
            "staticIpAddressesEnabled": True
        },
    }

    nouvel = create_assistant(payload)
    assistant_id = nouvel.get("id", "")

    print(f"\nAssistant créé.")
    print(f"   Nom : {nouvel.get('name')}")
    print(f"   ID  : {nouvel.get('id')}")
    print(f"   IPs statiques : 167.150.224.0/23")
    print(f"\nEtapes suivantes :")
    print(f"   1. Assigner cet assistant au numero Twilio dans Vapi -> Phone Numbers")
    print(f"   2. Ajouter le garage dans garages.json avec son phone_number_id\n")


def cmd_rename(assistant_id: str, nouveau_nom: str):
    """Renomme un assistant."""
    _check_vapi()
    a = get_assistant(assistant_id)
    print(f"\nRenommer : {a.get('name','-')} -> {nouveau_nom}")

    if not _confirmer("Confirmer ?"):
        print("Annulé.\n")
        return

    update_assistant(assistant_id, {"name": nouveau_nom})
    print(f"Assistant renommé en '{nouveau_nom}'\n")


def cmd_delete(assistant_id: str):
    """
    Supprime définitivement un assistant après double confirmation.
    - Dissocie l'assistant du numéro Twilio dans Vapi
    - Supprime l'assistant dans Vapi
    - Supprime le garage dans garages.json
    """
    _check_vapi()
    a = get_assistant(assistant_id)

    print(f"\nSuppression définitive de : {a.get('name')} ({assistant_id})")
    print("    Cette action est irréversible.\n")

    if not _confirmer("Confirmer la suppression ?"):
        print("Annulé.\n")
        return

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
        print(f"  Erreur suppression Vapi : {e}")
        return

    # ── Étape 3 - Supprimer le garage dans garages.json ──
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
    """
    Met à jour les keyterms du transcriber depuis un fichier texte.
    Une ligne = un keyterm.
    """
    _check_vapi()
    if not os.path.exists(fichier):
        print(f"Fichier introuvable : {fichier}")
        sys.exit(1)

    with open(fichier, "r", encoding="utf-8") as f:
        lignes = [l.strip() for l in f.readlines()]

    # Filtrer les lignes vides et les commentaires (commencent par ---)
    keyterms = [l for l in lignes if l and not l.startswith("---")]

    a = get_assistant(assistant_id)
    print(f"\nMise à jour des keyterms pour : {a.get('name')}")
    print(f"   {len(keyterms)} keyterms depuis : {fichier}\n")

    if len(keyterms) > 100:
        print(f"Deepgram limite à 100 keyterms. Seuls les 100 premiers seront utilisés.")
        keyterms = keyterms[:100]

    if not _confirmer("Confirmer ?"):
        print("Annulé.\n")
        return

    update_keyterms(assistant_id, keyterms)
    print(f"{len(keyterms)} keyterms mis à jour.\n")


def cmd_compare():
    """Compare les prompts de tous les assistants Movalib et détecte les divergences."""
    _check_vapi()
    print("\nComparaison des prompts Movalib\n")
    assistants = get_movalib_assistants()

    if not assistants:
        print("  Aucun assistant Movalib trouvé.\n")
        return

    prompts = {a.get("name"): _get_system_prompt(a) for a in assistants}
    valeurs = list(prompts.values())
    identiques = len(set(valeurs)) == 1

    for nom, prompt in prompts.items():
        print(f"  {nom} : {len(prompt)} caractères")

    print()
    if identiques:
        print("  Tous les assistants ont le même prompt.\n")
    else:
        print("  Les assistants ont des prompts différents.")
        print("      Lance 'update-prompt <fichier>' pour les resynchroniser.\n")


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

    nom_assistant = f"{MOVALIB_PREFIX}_{garage_name.replace(' ', '_')}"

    print(f"\nConfiguration du garage : {garage_name}")
    print(f"   Numéro Twilio  : {twilio_number}")
    print(f"   Nom assistant  : {nom_assistant}")
    print(f"   Ville          : {city or '-'}")
    print(f"   Budget/semaine : ${credits_semaine}\n")

    # Vérifier qu'un assistant avec ce nom n'existe pas déjà
    assistants = get_movalib_assistants()
    if any(a.get("name") == nom_assistant for a in assistants):
        print(f"Un assistant nommé '{nom_assistant}' existe déjà.")
        print(f"   Lance 'python -m vapi_manager list' pour voir tous les assistants.")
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
        template = get_assistant(TEMPLATE_ASSISTANT_ID)
        prompt   = _inject(load_default_prompt(), garage_name, garage_id)
        fm       = _inject(load_default_first_message(), garage_name)

        model_payload = _build_model_with_prompt(template, prompt)
        tools_post    = _inject_tools_post(template, garage_id)
        if tools_post:
            model_payload["tools"] = tools_post

        payload = {
            "name":                  nom_assistant,
            "model":                 model_payload,
            "voice":                 template.get("voice", {}),
            "transcriber":           template.get("transcriber", {}),
            "firstMessage":          fm,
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
        import json
        from vapi_manager.config import GARAGES_FILE

        # Charge le fichier existant
        try:
            with open(GARAGES_FILE, "r", encoding="utf-8") as f:
                garages = json.load(f)
        except FileNotFoundError:
            garages = []

        # Ajoute le nouveau garage
        garages.append({
            "twilio":          twilio_number,
            "name":            garage_name,
            "city":            city,
            "garage_id":       garage_id,
            "phone_number_id": phone_number_id,
            "credits_semaine": credits_semaine,
        })

        # Sauvegarde
        with open(GARAGES_FILE, "w", encoding="utf-8") as f:
            json.dump(garages, f, ensure_ascii=False, indent=2)

        print(f"  Garage ajouté dans garages.json")
    except Exception as e:
        print(f"  Erreur mise à jour garages.json : {e}")
        return

    # ── Résumé ──
    print(f"""
{'─'*55}
Garage configuré avec succès !

   Garage          : {garage_name}
   Numéro          : {twilio_number}
   Assistant ID    : {assistant_id}
   Phone Number ID : {phone_number_id}
{'─'*55}

Une étape manuelle reste nécessaire :
   Demander au garage de configurer le renvoi d'appel
   sur non-réponse vers {twilio_number} côté opérateur.
""")