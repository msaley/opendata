#!/usr/bin/env python3
"""Crée un article WordPress en BROUILLON, sous barrière de qualité.

Usage :
    python3 -I publier-article.py <article.html> \
        --titre "<Titre>" --slug <slug> --meta "<meta description>" \
        --mot-cle "<mot-clé principal>" --categorie <id> \
        [--image <couverture.webp>] [--media <id>] [--brouillon]

Ce script est le seul chemin de publication autorisé. Il existe pour deux
raisons :

1. **Une commande stable.** Une règle de permission ne peut viser qu'un nom de
   commande fixe. Autoriser `python3` en général reviendrait à tout autoriser ;
   autoriser ce script ne permet que de publier un article.

2. **Une barrière mécanique.** Le script exécute lui-même `controler-article.py`
   et refuse de publier si le contrôle signale la moindre erreur. La règle de
   l'étape 7 de PROMPT.md n'est donc plus une discipline, c'est un verrou.

Ce que le script ne fait jamais : modifier ou supprimer un article existant,
supprimer un média, afficher la valeur de WP_APP_PASSWORD.
"""

import argparse
import base64
import json
import os
import subprocess
import sys
import urllib.error
import urllib.request
from pathlib import Path
# `python3 -I` retire le dossier du script de sys.path (c'est le but de -P, que
# -I implique). On le remet, sinon `config` est introuvable. On garde -I pour le
# reste de ses protections : PYTHONPATH et les paquets utilisateur restent ignorés.
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))


from config import API

RACINE = Path(__file__).resolve().parent


def sortir(message, code=1):
    print(f"ERREUR : {message}", file=sys.stderr)
    sys.exit(code)


def identifiants():
    user = os.environ.get("WP_USER")
    mdp = os.environ.get("WP_APP_PASSWORD")
    if not user or not mdp:
        sortir("WP_USER ou WP_APP_PASSWORD absente de l'environnement.")
    jeton = base64.b64encode(f"{user}:{mdp}".encode()).decode()
    return f"Basic {jeton}"


def appel(chemin, methode="GET", corps=None, entetes=None, brut=None):
    """Appelle l'API WordPress. Ne journalise jamais l'en-tête d'autorisation."""
    url = f"{API}{chemin}"
    tetes = {"Authorization": identifiants()}
    tetes.update(entetes or {})
    donnees = brut
    if corps is not None:
        donnees = json.dumps(corps, ensure_ascii=False).encode("utf-8")
        tetes["Content-Type"] = "application/json; charset=utf-8"
    requete = urllib.request.Request(url, data=donnees, headers=tetes, method=methode)
    try:
        with urllib.request.urlopen(requete, timeout=120) as reponse:
            return json.loads(reponse.read().decode("utf-8"))
    except urllib.error.HTTPError as err:
        detail = err.read().decode("utf-8", "replace")[:400]
        sortir(f"{methode} {chemin} a renvoyé {err.code} : {detail}")
    except urllib.error.URLError as err:
        sortir(f"{methode} {chemin} injoignable : {err.reason}")


def controler(article, mot_cle):
    """Barrière objective : zéro erreur, sinon on ne publie pas."""
    commande = [
        sys.executable, "-I", str(RACINE / "controler-article.py"),
        str(article), "--mot-cle", mot_cle,
    ]
    resultat = subprocess.run(commande, capture_output=True, text=True, cwd=RACINE)
    print(resultat.stdout.rstrip())
    if resultat.stderr.strip():
        print(resultat.stderr.rstrip(), file=sys.stderr)
    derniere = [l for l in resultat.stdout.splitlines() if l.startswith("Bilan")]
    if resultat.returncode != 0 or not derniere or "0 erreur" not in derniere[-1]:
        return False
    return True


def televerser_image(chemin, titre):
    image = Path(chemin)
    if not image.is_file():
        sortir(f"Couverture introuvable : {image}")
    media = appel(
        "/media", "POST",
        entetes={
            "Content-Disposition": f"attachment; filename={image.name}",
            "Content-Type": "image/webp",
        },
        brut=image.read_bytes(),
    )
    appel(f"/media/{media['id']}", "POST", corps={"alt_text": titre})
    return media["id"]


def main():
    ap = argparse.ArgumentParser(description="Publie un article sur WordPress.")
    ap.add_argument("article", help="Chemin du fichier HTML de l'article")
    ap.add_argument("--titre", required=True)
    ap.add_argument("--slug", required=True)
    ap.add_argument("--meta", required=True, help="Meta description, 155 caractères au plus")
    ap.add_argument("--mot-cle", required=True, dest="mot_cle")
    ap.add_argument("--categorie", required=True, type=int)
    ap.add_argument("--image", help="Couverture WebP à téléverser et rattacher")
    ap.add_argument("--media", type=int, help="Identifiant d'un média déjà téléversé")
    ap.add_argument("--publier", action="store_true",
                    help="RÉSERVÉ À LA RESPONSABLE : publie si le contrôle passe. "
                         "Sans cette option, l'article est toujours créé en brouillon.")
    ap.add_argument("--brouillon", action="store_true",
                    help="(conservé pour compatibilité : c'est déjà le défaut)")
    args = ap.parse_args()

    article = Path(args.article)
    if not article.is_file():
        sortir(f"Article introuvable : {article}")
    if len(args.meta) > 155:
        sortir(f"Meta description trop longue : {len(args.meta)} caractères (155 au plus).")

    # Un slug déjà pris signale un doublon : on s'arrête plutôt que d'en créer un second.
    existant = appel(f"/posts?slug={args.slug}&status=any&_fields=id,status")
    if existant:
        sortir(f"Le slug « {args.slug} » existe déjà (post {existant[0]['id']}, "
               f"{existant[0]['status']}). Rien n'a été créé.")

    propre = controler(article, args.mot_cle)
    statut = "publish" if (propre and args.publier and not args.brouillon) else "draft"
    if not propre:
        print("\nContrôle en échec : l'article part en BROUILLON, pas en ligne.",
              file=sys.stderr)
    elif statut == "draft":
        print("\nContrôle passé. Brouillon créé : validation humaine avant publication.")

    media = args.media
    if args.image:
        media = televerser_image(args.image, args.titre)
        print(f"Couverture téléversée : média {media}")

    charge = {
        "title": args.titre,
        "slug": args.slug,
        "status": statut,
        "content": article.read_text(encoding="utf-8"),
        "excerpt": args.meta,
        "categories": [args.categorie],
        "meta": {
            "_yoast_wpseo_metadesc": args.meta,
            "_yoast_wpseo_focuskw": args.mot_cle,
        },
    }
    if media:
        charge["featured_media"] = media

    post = appel("/posts", "POST", corps=charge)
    print(f"\nStatut : {post['status']}")
    print(f"Post   : {post['id']}")
    print(f"Lien   : {post['link']}")

    # Vérification d'intégrité : WordPress a-t-il conservé le HTML tel quel ?
    # Un compte sans la capacité unfiltered_html retire le <style> et le
    # JSON-LD sans rien signaler. Comparer les octets le révèle.
    relu = appel(f"/posts/{post['id']}?context=edit&_fields=content")
    local = len(charge["content"])
    ligne = len(relu["content"]["raw"])
    print(f"Contenu : {ligne} octets en ligne contre {local} en local — "
          f"{'identique' if ligne == local else 'DIFFERENT, à vérifier'}")

    sys.exit(0 if propre else 2)


if __name__ == "__main__":
    main()
