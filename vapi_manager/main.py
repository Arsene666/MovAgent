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
    cmd_update_keyterms, cmd_compare, cmd_setup_garage,
)


HELP = """
Movalib — Gestionnaire d'assistants Vapi
─────────────────────────────────────────────────────────────
Commandes disponibles :

  list
      Liste tous les assistants Movalib avec leurs infos clés.

  show <id>
      Affiche le prompt complet et le first message d'un assistant.

  update-prompt <fichier.md>
      Met à jour le prompt sur TOUS les assistants Movalib.
      Le fichier doit contenir {garage_name} aux endroits voulus.

  update-fm <fichier.txt>
      Met à jour le first message sur TOUS les assistants Movalib.
      Le fichier doit contenir {garage_name} aux endroits voulus.

  update-one <id> [--prompt <fichier>] [--fm <fichier>]
      Met à jour le prompt et/ou le first message d'un seul assistant.

  create "<nom du garage>"
      Crée un assistant depuis le template. N'importe pas le numéro.

  setup-garage "<nom>" <twilio_number> <garage_id> [<city>] [<credits>]
      Configure un garage complet en une seule commande :
        1. Importe le numéro Twilio dans Vapi
        2. Crée l'assistant depuis le template
        3. Assigne l'assistant au numéro
        4. Ajoute le garage dans garages.json
      Les credentials Twilio sont lus depuis le .env.

  rename <id> "<nouveau nom>"
      Renomme un assistant.

  delete <id>
      Supprime définitivement un assistant (avec confirmation).

  compare
      Compare les prompts de tous les assistants Movalib.

─────────────────────────────────────────────────────────────
Exemples :

  python -m vapi_manager list
  python -m vapi_manager show 3e0f0f82-eb65-46c4-8160-e87e6ab8db3c
  python -m vapi_manager update-prompt prompts/system_prompt.md
  python -m vapi_manager update-fm prompts/first_message.txt
  python -m vapi_manager update-one 3e0f0f82 --prompt prompts/system_prompt.md
  python -m vapi_manager create "Garage Dupont"
  python -m vapi_manager setup-garage "Garage Martin" +33123456789 185 "Paris 11e" 10
  python -m vapi_manager rename 3e0f0f82 "MovAgent_Garage_Martin"
  python -m vapi_manager delete 3e0f0f82
  python -m vapi_manager compare
─────────────────────────────────────────────────────────────
"""


def parse_update_one_args(args: list) -> tuple:
    """Parse les arguments --prompt et --fm pour la commande update-one."""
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

    # ── list ──
    if cmd == "list":
        cmd_list()

    # ── show ──
    elif cmd == "show":
        if len(sys.argv) < 3:
            print("Usage : python -m vapi_manager show <id>")
            sys.exit(1)
        cmd_show(sys.argv[2])

    # ── update-prompt ──
    elif cmd == "update-prompt":
        if len(sys.argv) < 3:
            print("Usage : python -m vapi_manager update-prompt <fichier.md>")
            sys.exit(1)
        cmd_update_prompt(sys.argv[2])

    # ── update-fm ──
    elif cmd == "update-fm":
        if len(sys.argv) < 3:
            print("Usage : python -m vapi_manager update-fm <fichier.txt>")
            sys.exit(1)
        cmd_update_first_message(sys.argv[2])

    # ── update-one ──
    elif cmd == "update-one":
        if len(sys.argv) < 3:
            print("Usage : python -m vapi_manager update-one <id> [--prompt <f>] [--fm <f>]")
            sys.exit(1)
        aid = sys.argv[2]
        fp, fm = parse_update_one_args(sys.argv[3:])
        if not fp and not fm:
            print("❌  Spécifie au moins --prompt <fichier> ou --fm <fichier>")
            sys.exit(1)
        cmd_update_one(aid, fp, fm)

    # ── create ──
    elif cmd == "create":
        if len(sys.argv) < 4:
            print('Usage : python -m vapi_manager create "Nom du Garage" <garage_id>')
            sys.exit(1)
        cmd_create(sys.argv[2], sys.argv[3])

    # ── setup-garage ──
    elif cmd == "setup-garage":
        if len(sys.argv) < 5:
            print('Usage : python -m vapi_manager setup-garage "Nom" +33XXXXXXXXX <garage_id> ["Ville"] [credits]')
            sys.exit(1)
            
        garage_name = sys.argv[2]
        twilio_number = sys.argv[3]
        garage_id     = sys.argv[4]
        city = sys.argv[5] if len(sys.argv) > 5 else ""
        credits = int(sys.argv[6]) if len(sys.argv) > 6 else 10
        cmd_setup_garage(
            garage_name=garage_name,
            twilio_number=twilio_number,
            city=city,
            garage_id = garage_id,
            credits_semaine=credits,
        )

    # ── rename ──
    elif cmd == "rename":
        if len(sys.argv) < 4:
            print('Usage : python -m vapi_manager rename <id> "Nouveau nom"')
            sys.exit(1)
        cmd_rename(sys.argv[2], " ".join(sys.argv[3:]))

    # ── delete ──
    elif cmd == "delete":
        if len(sys.argv) < 3:
            print("Usage : python -m vapi_manager delete <id>")
            sys.exit(1)
        cmd_delete(sys.argv[2])

    # ── update-keyterms ──
    elif cmd == "update-keyterms":
        if len(sys.argv) < 4:
            print("Usage : python -m vapi_manager update-keyterms <id> <fichier.txt>")
            sys.exit(1)
        cmd_update_keyterms(sys.argv[2], sys.argv[3])

    # ── compare ──
    elif cmd == "compare":
        cmd_compare()

    # ── commande inconnue ──
    else:
        print(f"❌  Commande inconnue : '{cmd}'")
        print(HELP)
        sys.exit(1)


if __name__ == "__main__":
    main()