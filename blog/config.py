#!/usr/bin/env python3
"""Charge site.json et en dérive ce dont les scripts ont besoin.

Un seul fichier de configuration pour toute la chaîne : si une valeur est
définie à deux endroits, elle finira par diverger. Tout vient d'ici.
"""

import json
import sys
from pathlib import Path
from urllib.parse import urlparse

RACINE = Path(__file__).resolve().parent


def charger():
    chemin = RACINE / "site.json"
    if not chemin.is_file():
        raise SystemExit(f"Configuration introuvable : {chemin}")
    try:
        cfg = json.loads(chemin.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise SystemExit(f"site.json n'est pas un JSON valide : {exc}")
    manques = [c for c in ("site", "auteur", "produits", "article") if c not in cfg]
    if manques:
        raise SystemExit(f"site.json : sections manquantes {manques}")
    if "monsite.com" in cfg["site"]["domaine"]:
        print(
            "ATTENTION : site.json contient encore les valeurs d'exemple "
            "(domaine = monsite.com). Remplis-le avant d'aller plus loin.",
            file=sys.stderr,
        )
    return cfg


CFG = charger()

DOMAINE = CFG["site"]["domaine"]
API = f"https://{DOMAINE}/wp-json/wp/v2"
ART = CFG["article"]
CONTRAINTES = CFG.get("contraintes", {})


def hotes_produits():
    """Hôtes des CTA, extraits des URL des produits.

    Ils vivent souvent sur des sous-domaines (app.…, formation.…). Un contrôle
    de liens qui ne filtre que le domaine principal ne les teste donc jamais —
    c'est exactement comme un lien de CTA reste mort pendant des semaines.
    """
    hotes = set()
    for p in CFG.get("produits", []):
        h = urlparse(p["url"]).netloc
        if h:
            hotes.add(h)
    return sorted(hotes)


def urls_produits():
    return [p["url"] for p in CFG.get("produits", [])]
