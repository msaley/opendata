#!/usr/bin/env python3
"""Interroge Google Search Console pour alimenter le choix des sujets d'articles.

Deux modes d'authentification, essayés dans cet ordre.

MODE RELAIS (recommandé) — aucune clé privée dans cet environnement.
Un script Apps Script déployé dans le compte Google du propriétaire du site
interroge Search Console avec son autorisation. Ici, on ne détient qu'une URL et un jeton
partagé, révocables en quelques secondes et sans valeur hors de ce seul usage.
    GSC_RELAY_URL    URL de déploiement de l'application web Apps Script
    GSC_RELAY_TOKEN  jeton partagé défini dans les propriétés du script
Mise en place : SEARCH-CONSOLE.md

MODE COMPTE DE SERVICE (repli) — une clé privée Google doit être présente.
    GSC_SERVICE_ACCOUNT_JSON  le contenu JSON de la clé du compte de service
                              (ou, à défaut, GSC_KEY_FILE = chemin du fichier)
    GSC_SITE_URL              propriété Search Console
                              (défaut : sc-domain:<domaine de site.json>)

Commandes :
    python3 -I search-console.py requetes      [--jours 90] [--limite 100]
    python3 -I search-console.py opportunites  [--jours 90]
    python3 -I search-console.py pages         [--jours 90]
    python3 -I search-console.py verifier

« opportunites » est la commande utile pour choisir un sujet : elle remonte les
requêtes déjà vues par Google mais mal servies — beaucoup d'impressions, une
position entre 5 et 30, un CTR faible. Ce sont des articles à écrire ou à
renforcer, avec une demande déjà prouvée.

La clé du compte de service n'est jamais affichée ni journalisée.
"""

import argparse
import json
import os
import sys
import time
from datetime import date, timedelta

import jwt
import requests
# `python3 -I` retire le dossier du script de sys.path (c'est le but de -P, que
# -I implique). On le remet, sinon `config` est introuvable. On garde -I pour le
# reste de ses protections : PYTHONPATH et les paquets utilisateur restent ignorés.
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))


from config import DOMAINE

TOKEN_URL = "https://oauth2.googleapis.com/token"
API = "https://searchconsole.googleapis.com/webmasters/v3"
SCOPE = "https://www.googleapis.com/auth/webmasters.readonly"
SITE = os.environ.get("GSC_SITE_URL", f"sc-domain:{DOMAINE}")


class Relais:
    """Accès via l'application web Apps Script. Aucune clé ici."""

    mode = "relais"

    def __init__(self, url, jeton):
        self.url = url.rstrip("/")
        self.jeton = jeton

    def _get(self, params):
        params = dict(params, jeton=self.jeton)
        rep = appeler("GET", self.url, params=params, allow_redirects=True)
        if rep.status_code != 200:
            raise SystemExit(
                f"Le relais a répondu {rep.status_code}.\n"
                "Vérifie que le déploiement est bien « Tout le monde » et que "
                "GSC_RELAY_URL pointe sur l'URL /exec du déploiement.\n"
                f"Réponse : {rep.text[:300]}"
            )
        try:
            data = rep.json()
        except ValueError:
            raise SystemExit(
                "Le relais n'a pas renvoyé du JSON. C'est en général une page "
                "de connexion Google : le déploiement n'est pas accessible "
                "sans authentification.\n"
                "Redéploie avec « Qui a accès : Tout le monde ».\n"
                f"Début de la réponse : {rep.text[:200]}"
            )
        if not data.get("ok"):
            raise SystemExit(f"Erreur renvoyée par le relais : {data.get('erreur')}")
        return data

    def sites(self):
        d = self._get({"action": "sites"})
        return d["sites"], d.get("site_epingle", "?")

    def query(self, dimensions, debut, fin, limite):
        return self._get(
            {
                "action": "query",
                "dimensions": ",".join(dimensions),
                "startDate": debut,
                "endDate": fin,
                "rowLimit": limite,
            }
        )["rows"]


class CompteDeService:
    """Accès direct avec une clé privée Google."""

    mode = "compte de service"

    def __init__(self, cle):
        self.acces = jeton(cle)

    def sites(self):
        rep = appeler(
            "GET", f"{API}/sites", headers={"Authorization": f"Bearer {self.acces}"}
        )
        if rep.status_code != 200:
            raise SystemExit(f"Erreur API ({rep.status_code}) : {rep.text[:300]}")
        entrees = rep.json().get("siteEntry", [])
        return (
            [
                {"siteUrl": s["siteUrl"], "permissionLevel": s.get("permissionLevel", "?")}
                for s in entrees
            ],
            SITE,
        )

    def query(self, dimensions, debut, fin, limite):
        corps = {
            "startDate": debut,
            "endDate": fin,
            "dimensions": dimensions,
            "rowLimit": limite,
        }
        rep = appeler(
            "POST",
            f"{API}/sites/{requests.utils.quote(SITE, safe='')}/searchAnalytics/query",
            headers={"Authorization": f"Bearer {self.acces}"},
            json=corps,
        )
        if rep.status_code == 403:
            raise SystemExit(
                f"403 : le compte de service n'a pas accès à « {SITE} ».\n"
                "Ajoute son adresse comme utilisateur dans Search Console "
                "(Paramètres → Utilisateurs et autorisations), puis réessaie."
            )
        if rep.status_code != 200:
            raise SystemExit(f"Erreur API ({rep.status_code}) : {rep.text[:300]}")
        return rep.json().get("rows", [])


def connexion():
    """Choisit le mode disponible, en préférant le relais."""
    url = os.environ.get("GSC_RELAY_URL", "").strip()
    jeton_relais = os.environ.get("GSC_RELAY_TOKEN", "").strip()
    if url and jeton_relais:
        return Relais(url, jeton_relais)
    if url or jeton_relais:
        raise SystemExit(
            "Mode relais incomplet : GSC_RELAY_URL et GSC_RELAY_TOKEN doivent "
            "être définis tous les deux.\nProcédure : blog/SEARCH-CONSOLE.md"
        )
    if os.environ.get("GSC_SERVICE_ACCOUNT_JSON") or os.environ.get("GSC_KEY_FILE"):
        return CompteDeService(charger_cle())
    raise SystemExit(
        "Aucun accès configuré.\n"
        "Mode recommandé — relais Apps Script : définis GSC_RELAY_URL et "
        "GSC_RELAY_TOKEN.\n"
        "Mode de repli — compte de service : définis GSC_SERVICE_ACCOUNT_JSON "
        "ou GSC_KEY_FILE.\n"
        "Procédure complète : blog/SEARCH-CONSOLE.md"
    )


def charger_cle():
    brut = os.environ.get("GSC_SERVICE_ACCOUNT_JSON", "").strip()
    if not brut:
        chemin = os.environ.get("GSC_KEY_FILE", "").strip()
        if chemin:
            try:
                brut = open(chemin, encoding="utf-8").read()
            except OSError as exc:
                raise SystemExit(f"Clé illisible dans GSC_KEY_FILE : {exc}")
    if not brut:
        raise SystemExit(
            "Aucune clé de compte de service.\n"
            "Définis GSC_SERVICE_ACCOUNT_JSON (contenu JSON) ou GSC_KEY_FILE "
            "(chemin du fichier) dans les variables d'environnement.\n"
            "Procédure complète : blog/SEARCH-CONSOLE.md"
        )
    try:
        cle = json.loads(brut)
    except json.JSONDecodeError as exc:
        raise SystemExit(f"GSC_SERVICE_ACCOUNT_JSON n'est pas un JSON valide : {exc}")
    for champ in ("client_email", "private_key", "token_uri"):
        if champ not in cle:
            raise SystemExit(f"Clé incomplète : champ « {champ} » absent.")
    return cle


def appeler(methode, url, **kw):
    """Appel HTTP avec un message clair si le réseau est bloqué."""
    try:
        return requests.request(methode, url, timeout=kw.pop("timeout", 60), **kw)
    except requests.exceptions.RequestException as exc:
        hote = url.split("/")[2]
        raise SystemExit(
            f"Impossible de joindre {hote} : {exc.__class__.__name__}.\n"
            "Si l'erreur mentionne un tunnel CONNECT ou un code 403 du proxy, "
            "c'est la politique réseau de l'environnement qui bloque l'hôte.\n"
            "Autorise oauth2.googleapis.com et searchconsole.googleapis.com dans "
            "les domaines autorisés de l'environnement.\n"
            "Procédure : blog/SEARCH-CONSOLE.md"
        )


def jeton(cle):
    """Échange un JWT signé contre un jeton d'accès OAuth2."""
    maintenant = int(time.time())
    assertion = jwt.encode(
        {
            "iss": cle["client_email"],
            "scope": SCOPE,
            "aud": cle.get("token_uri", TOKEN_URL),
            "iat": maintenant,
            "exp": maintenant + 3600,
        },
        cle["private_key"],
        algorithm="RS256",
    )
    rep = appeler(
        "POST",
        cle.get("token_uri", TOKEN_URL),
        data={
            "grant_type": "urn:ietf:params:oauth:grant-type:jwt-bearer",
            "assertion": assertion,
        },
    )
    if rep.status_code != 200:
        raise SystemExit(
            f"Échec de l'authentification Google ({rep.status_code}) : {rep.text[:300]}"
        )
    return rep.json()["access_token"]


def interroger(conn, dimensions, jours, limite=1000):
    fin = date.today() - timedelta(days=2)  # GSC a ~2 jours de latence
    return conn.query(
        dimensions, (fin - timedelta(days=jours)).isoformat(), fin.isoformat(), limite
    )


def tableau(lignes, entetes, colonnes):
    largeurs = [
        max(len(e), max((len(str(c(l))) for l in lignes), default=0))
        for e, c in zip(entetes, colonnes)
    ]
    sep = "  "
    print(sep.join(e.ljust(w) for e, w in zip(entetes, largeurs)))
    print(sep.join("-" * w for w in largeurs))
    for l in lignes:
        print(sep.join(str(c(l)).ljust(w) for c, w in zip(colonnes, largeurs)))


def cmd_verifier(conn, _args):
    sites, attendu = conn.sites()
    print(f"Connexion réussie (mode : {conn.mode}).\n")
    if not sites:
        raise SystemExit(
            "Aucune propriété accessible. Vérifie les autorisations dans "
            "Search Console (Paramètres → Utilisateurs et autorisations)."
        )
    print("Propriétés accessibles :")
    for entree in sites:
        marque = " <= utilisée" if entree["siteUrl"] == attendu else ""
        print(f"  {entree['siteUrl']}  ({entree['permissionLevel']}){marque}")
    if not any(e["siteUrl"] == attendu for e in sites):
        print(
            f"\nATTENTION : la propriété « {attendu} » n'est pas dans cette "
            "liste. Corrige la configuration."
        )


def cmd_requetes(conn, args):
    lignes = interroger(conn, ["query"], args.jours, args.limite)
    lignes.sort(key=lambda r: r["impressions"], reverse=True)
    print(f"Top requêtes sur {args.jours} jours\n")
    tableau(
        lignes[: args.limite],
        ["Requête", "Impr.", "Clics", "CTR", "Position"],
        [
            lambda r: r["keys"][0],
            lambda r: r["impressions"],
            lambda r: r["clicks"],
            lambda r: f"{r['ctr'] * 100:.1f}%",
            lambda r: f"{r['position']:.1f}",
        ],
    )


def cmd_pages(conn, args):
    lignes = interroger(conn, ["page"], args.jours, 200)
    lignes.sort(key=lambda r: r["clicks"], reverse=True)
    print(f"Pages par clics sur {args.jours} jours\n")
    tableau(
        lignes,
        ["Page", "Clics", "Impr.", "CTR", "Position"],
        [
            lambda r: r["keys"][0].replace(f"https://{DOMAINE}", ""),
            lambda r: r["clicks"],
            lambda r: r["impressions"],
            lambda r: f"{r['ctr'] * 100:.1f}%",
            lambda r: f"{r['position']:.1f}",
        ],
    )


def cmd_opportunites(conn, args):
    """Requêtes à demande prouvée mais mal servies."""
    lignes = interroger(conn, ["query"], args.jours, 1000)
    retenues = [
        r
        for r in lignes
        if r["impressions"] >= args.min_impressions and 5 <= r["position"] <= 30
    ]
    # Score : volume vu, pondéré par la marge de progression de la position.
    for r in retenues:
        r["_score"] = r["impressions"] * (r["position"] - 4) / 26
    retenues.sort(key=lambda r: r["_score"], reverse=True)

    print(
        f"Opportunités sur {args.jours} jours\n"
        f"Requêtes avec au moins {args.min_impressions} impressions et une "
        "position entre 5 et 30 :\n"
        "Google montre déjà le site sur ces requêtes sans qu'il soit bien "
        "placé. Un article dédié, ou le renforcement d'un article existant,\n"
        "y a une demande prouvée.\n"
    )
    if not retenues:
        print(
            "Aucune requête ne remplit ces critères. Abaisse --min-impressions "
            "ou élargis --jours."
        )
        return
    tableau(
        retenues[:40],
        ["Requête", "Impr.", "Clics", "CTR", "Position"],
        [
            lambda r: r["keys"][0],
            lambda r: r["impressions"],
            lambda r: r["clicks"],
            lambda r: f"{r['ctr'] * 100:.1f}%",
            lambda r: f"{r['position']:.1f}",
        ],
    )


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument(
        "commande", choices=["requetes", "pages", "opportunites", "verifier"]
    )
    ap.add_argument("--jours", type=int, default=90)
    ap.add_argument("--limite", type=int, default=100)
    ap.add_argument("--min-impressions", type=int, default=30)
    args = ap.parse_args()

    conn = connexion()
    {
        "verifier": cmd_verifier,
        "requetes": cmd_requetes,
        "pages": cmd_pages,
        "opportunites": cmd_opportunites,
    }[args.commande](conn, args)
    return 0


if __name__ == "__main__":
    sys.exit(main())
