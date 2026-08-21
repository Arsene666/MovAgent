"""
main.py — Point d'entrée CLI du gestionnaire d'assistants Movalib
==================================================================
Usage :
    python -m vapi_manager <commande> [arguments]

Depuis la racine du projet.
"""

import sys
from vapi_manager.commands import (
    cmd_list, cmd_show,
    cmd_update_prompt, cmd_update_first_message, cmd_update_one,
    cmd_create, cmd_rename, cmd_delete,
    cmd_update_keyterms, cmd_compare,
    cmd_setup_garage, cmd_disable, cmd_enable,
)


HELP = """
Movalib — Gestionnaire d'assistants Vapi
─────────────────────────────────────────────────────────────
Architecture : le numéro Twilio n'a jamais d'assistant assigné.
Le Server URL du numéro décide dynamiquement quel assistant utiliser
et si l'appel doit être accepté (vérification budget et période).

Commandes disponibles :

  list
      Liste tous les assistants Movalib avec statut, numéro et infos clés.

  show <id>
      Affiche le prompt et le first message d'un assistant.

  setup-garage "Nom" +33X <garage_id> ["Ville"] [credits]
      Configure un garage complet en une seule commande :
        1. Importe le numéro Twilio dans Vapi (sans assistant assigné)
        2. Crée l'assistant depuis le template (avec Static IPs)
        3. Configure le Server URL sur le numéro
        4. Ajoute le garage dans garages.json

  create "Nom" <garage_id>
      Crée uniquement un assistant sans importer de numéro.

  disable <id>
      Désactive un garage (actif=false dans garages.json).
      Le Server URL refusera les prochains appels — messagerie vocale Twilio.

  enable <id>
      Réactive un garage (actif=true dans garages.json).
      Le Server URL acceptera à nouveau les appels.

  update-prompt <fichier.md>
      Met à jour le prompt sur TOUS les assistants Movalib.

  update-fm <fichier.txt>
      Met à jour le first message sur TOUS les assistants Movalib.

  update-one <id> [--prompt <f>] [--fm <f>]
      Met à jour le prompt et/ou le first message d'un seul assistant.

  update-keyterms <id> <fichier.txt>
      Met à jour les keyterms du transcriber Deepgram.

  rename <id> "Nouveau nom"
      Renomme un assistant.

  delete <id>
      Supprime définitivement un assistant et le retire de garages.json.

  compare
      Compare les prompts de tous les assistants Movalib.

─────────────────────────────────────────────────────────────
Exemples :

  python -m vapi_manager list
  python -m vapi_manager setup-garage "Garage Martin" +33123456789 185 "Paris 11e" 20
  python -m vapi_manager disable 3e0f0f82
  python -m vapi_manager enable 3e0f0f82
  python -m vapi_manager update-prompt prompts/system_prompt.md
  python -m vapi_manager update-keyterms <id> keyterms_stt.txt
  python -m vapi_manager delete 3e0f0f82
  python -m vapi_manager compare
─────────────────────────────────────────────────────────────
"""


def parse_update_one_args(args: list) -> tuple:
    fp = fm = None
    i = 0
    while i < len(args):
        if args[i] == "--prompt" and i + 1 < len(args):
            fp = args[i + 1]; i += 2
        elif args[i] == "--fm" and i + 1 < len(args):
            fm = args[i + 1]; i += 2
        else:
            i += 1
    return fp, fm


def main():
    if len(sys.argv) < 2:
        print(HELP)
        sys.exit(0)

    cmd = sys.argv[1]

    if cmd == "list":
        cmd_list()

    elif cmd == "show":
        if len(sys.argv) < 3:
            print("Usage : python -m vapi_manager show <id>")
            sys.exit(1)
        cmd_show(sys.argv[2])

    elif cmd == "update-prompt":
        if len(sys.argv) < 3:
            print("Usage : python -m vapi_manager update-prompt <fichier.md>")
            sys.exit(1)
        cmd_update_prompt(sys.argv[2])

    elif cmd == "update-fm":
        if len(sys.argv) < 3:
            print("Usage : python -m vapi_manager update-fm <fichier.txt>")
            sys.exit(1)
        cmd_update_first_message(sys.argv[2])

    elif cmd == "update-one":
        if len(sys.argv) < 3:
            print("Usage : python -m vapi_manager update-one <id> [--prompt <f>] [--fm <f>]")
            sys.exit(1)
        aid = sys.argv[2]
        fp, fm = parse_update_one_args(sys.argv[3:])
        if not fp and not fm:
            print("Specifier au moins --prompt <fichier> ou --fm <fichier>")
            sys.exit(1)
        cmd_update_one(aid, fp, fm)

    elif cmd == "create":
        if len(sys.argv) < 4:
            print('Usage : python -m vapi_manager create "Nom du Garage" <garage_id>')
            sys.exit(1)
        cmd_create(sys.argv[2], sys.argv[3])

    elif cmd == "setup-garage":
        if len(sys.argv) < 5:
            print('Usage : python -m vapi_manager setup-garage "Nom" +33X <garage_id> ["Ville"] [credits]')
            sys.exit(1)
        garage_name   = sys.argv[2]
        twilio_number = sys.argv[3]
        garage_id     = sys.argv[4]
        city          = sys.argv[5] if len(sys.argv) > 5 else ""
        credits       = int(sys.argv[6]) if len(sys.argv) > 6 else 20
        cmd_setup_garage(
            garage_name=garage_name,
            twilio_number=twilio_number,
            garage_id=garage_id,
            city=city,
            credits_semaine=credits,
        )

    elif cmd == "disable":
        if len(sys.argv) < 3:
            print("Usage : python -m vapi_manager disable <id>")
            sys.exit(1)
        cmd_disable(sys.argv[2])

    elif cmd == "enable":
        if len(sys.argv) < 3:
            print("Usage : python -m vapi_manager enable <id>")
            sys.exit(1)
        cmd_enable(sys.argv[2])

    elif cmd == "rename":
        if len(sys.argv) < 4:
            print('Usage : python -m vapi_manager rename <id> "Nouveau nom"')
            sys.exit(1)
        cmd_rename(sys.argv[2], " ".join(sys.argv[3:]))

    elif cmd == "delete":
        if len(sys.argv) < 3:
            print("Usage : python -m vapi_manager delete <id>")
            sys.exit(1)
        cmd_delete(sys.argv[2])

    elif cmd == "update-keyterms":
        if len(sys.argv) < 4:
            print("Usage : python -m vapi_manager update-keyterms <id> <fichier.txt>")
            sys.exit(1)
        cmd_update_keyterms(sys.argv[2], sys.argv[3])

    elif cmd == "compare":
        cmd_compare()

    else:
        print(f"Commande inconnue : '{cmd}'")
        print(HELP)
        sys.exit(1)


if __name__ == "__main__":
    main()