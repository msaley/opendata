#!/usr/bin/env python3
"""Génère les fichiers finaux à partir de site.json.

    python3 -I initialiser.py

Produit, en remplaçant chaque jeton {{…}} par la valeur configurée :
  - PROMPT.md               depuis PROMPT.modele.md
  - TACHE-PLANIFIEE.md      depuis TACHE-PLANIFIEE.modele.md
  - modele-article.html     depuis modele-article.modele.html

Relance-le après chaque modification de site.json. Les fichiers .modele.md et
.modele.html sont la source : ne les édite que pour changer la consigne ou le
gabarit eux-mêmes. Les fichiers générés sont écrasés à chaque passage.
"""

import re
import sys
from pathlib import Path
# `python3 -I` retire le dossier du script de sys.path (c'est le but de -P, que
# -I implique). On le remet, sinon `config` est introuvable. On garde -I pour le
# reste de ses protections : PYTHONPATH et les paquets utilisateur restent ignorés.
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))


from config import CFG

RACINE = Path(__file__).resolve().parent


def rgb_de(hexa):
    hexa = hexa.lstrip("#")
    return ",".join(str(int(hexa[i:i + 2], 16)) for i in (0, 2, 4))


def liste_produits():
    lignes = []
    for p in CFG["produits"]:
        lignes.append(f"- **{p['nom']}** : {p['url']}")
    return "\n".join(lignes)


def phrase_concurrents():
    c = CFG.get("contraintes", {}).get("concurrents", [])
    if not c:
        return "Aucun concurrent identifié pour l'instant."
    return f"Concurrents suivis : {', '.join(c)}."


def jetons():
    s, a, art, c = CFG["site"], CFG["auteur"], CFG["article"], CFG["couleurs"]
    cont = CFG.get("contraintes", {})
    nl = CFG.get("newsletter", {})
    d, pl, couv = CFG["depot"], CFG["planification"], CFG["couverture"]

    interdits = cont.get("expressions_interdites", [])
    mentions = [m[1] for m in cont.get("mentions_obligatoires", [])]

    return {
        "SITE_NOM": s["nom"],
        "DOMAINE": s["domaine"],
        "LANGUE": s.get("langue", "fr-FR"),
        "THEMATIQUE": s["thematique"],
        "AUDIENCE": s["audience"],

        "AUTEUR_NOM": a["nom"],
        "AUTEUR_FONCTION": a["fonction"],
        "AUTEUR_PROFIL": a.get("url_profil", ""),
        "AUTEUR_AUTRE_PROFIL": (a.get("autres_profils") or [""])[0],
        "EXPERTISES": ", ".join(f'"{e}"' for e in a.get("expertises", [])),

        "LISTE_PRODUITS": liste_produits(),
        "CONCURRENTS_PHRASE": phrase_concurrents(),
        "CONCURRENTS": ", ".join(cont.get("concurrents", [])) or "aucun",
        "INTERDITS": ", ".join(f"« {m} »" for m in interdits) or "aucune",
        "MENTIONS": ", ".join(f"« {m} »" for m in mentions) or "aucune",
        "REGLE_AUTORITE": cont.get("regle_autorite_metier", "") or "",

        "MOTS_MIN": art["mots_min"],
        "MOTS_MAX": art["mots_max"],
        "SECTION_MAX": art["section_max"],
        "KW_MIN": art["mot_cle_min"],
        "KW_MAX": art["mot_cle_max"],
        "LIENS_MIN": art["liens_internes_min"],
        "LIENS_MAX": art["liens_internes_max"],
        "FAQ_MIN": art["faq_min"],
        "FAQ_MAX": art["faq_max"],
        "CONTENEUR": art["classe_conteneur"],

        "COUV_L": couv["largeur"],
        "COUV_H": couv["hauteur"],

        "NL_OUVERTURE": nl.get("ouverture", "Bonjour,"),
        "NL_SIGNATURE": nl.get("signature", s["nom"]),
        "NL_DISCLAIMER": nl.get("disclaimer", ""),

        "DEPOT": d["nom"],
        "BRANCHE": d["branche"],
        "DOSSIER": d["dossier"],

        "FUSEAU": pl["fuseau"],
        "HEURE": pl["heure"],
        "CRON": pl["cron"],

        "C_FOND": c["fond_sombre"],
        "C_FOND_CLAIR": c["fond_sombre_clair"],
        "C_ACCENT": c["accent"],
        "C_ACCENT_DK": c["accent_fonce"],
        "C_PALE": c["accent_pale"],
        "C_PALE2": c["accent_pale_2"],
        "RGB_FOND": rgb_de(c["fond_sombre"]),
        "RGB_ACCENT": rgb_de(c["accent"]),
        "RGB_ACCENT_DK": rgb_de(c["accent_fonce"]),
    }


def rendre(source, cible, valeurs):
    texte = (RACINE / source).read_text(encoding="utf-8")
    for cle, val in valeurs.items():
        texte = texte.replace("{{" + cle + "}}", str(val))
    restants = sorted(set(re.findall(r"\{\{([A-Z_0-9]+)\}\}", texte)))
    (RACINE / cible).write_text(texte, encoding="utf-8")
    return restants


def main():
    valeurs = jetons()
    souci = False
    for source, cible in [
        ("PROMPT.modele.md", "PROMPT.md"),
        ("TACHE-PLANIFIEE.modele.md", "TACHE-PLANIFIEE.md"),
    ]:
        restants = rendre(source, cible, valeurs)
        etat = f"jetons non résolus : {restants}" if restants else "complet"
        print(f"  {cible:28} {etat}")
        souci = souci or bool(restants)

    restants = rendre("modele-article.modele.html", "modele-article.html", valeurs)
    etat = f"jetons non résolus : {restants}" if restants else "complet"
    print(f"  {'modele-article.html':28} {etat}")
    souci = souci or bool(restants)

    print("\nFait." if not souci else "\nTermine, mais des jetons restent a resoudre.")
    print("Prochaine etape : lis README.md, section « Mise en place ».")
    return 1 if souci else 0


if __name__ == "__main__":
    sys.exit(main())
