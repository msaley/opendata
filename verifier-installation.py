#!/usr/bin/env python3
"""Vérifie que la chaîne est installable et que rien ne manque.

    python3 -I verifier-installation.py

À lancer avant le premier article, et avant de créer la tâche planifiée.
Ne publie rien, ne modifie rien. Ne révèle jamais la valeur d'un secret.

GARDE-FOU IMPORTANT : le test d'accès WordPress envoie les identifiants
`WP_USER` / `WP_APP_PASSWORD` au domaine inscrit dans site.json. Il est donc
refusé tant que site.json contient encore les valeurs d'exemple — sans quoi on
enverrait les identifiants d'un site vers un domaine qui n'est pas le sien.
C'est une erreur facile à commettre quand on duplique ce kit.
"""

import importlib
import os
import sys
from pathlib import Path

RACINE = Path(__file__).resolve().parent
ok, soucis = [], []


def dire(bon, message):
    (ok if bon else soucis).append(message)

# `python3 -I` retire le dossier du script de sys.path (c'est le but de -P, que
# -I implique). On le remet, sinon `config` est introuvable. On garde -I pour le
# reste de ses protections : PYTHONPATH et les paquets utilisateur restent ignorés.
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))


# --- Configuration ---
try:
    from config import API, CFG, DOMAINE, hotes_produits
except SystemExit as exc:
    print(f"ERREUR : {exc}")
    sys.exit(1)

EXEMPLE = "monsite.com" in DOMAINE
dire(not EXEMPLE,
     f"site.json lu — site « {CFG['site']['nom']} », domaine {DOMAINE}"
     if not EXEMPLE else
     "site.json contient encore les valeurs d'exemple : remplis-le avant tout")

# --- Fichiers attendus ---
for f in ("PROMPT.md", "TACHE-PLANIFIEE.md"):
    chemin = RACINE / f
    if chemin.is_file():
        reste = chemin.read_text(encoding="utf-8").count("{{")
        dire(reste == 0,
             f"{f} généré" if reste == 0
             else f"{f} contient encore {reste} jeton(s) : relance initialiser.py")
    else:
        dire(False, f"{f} absent : lance « python3 -I initialiser.py »")

gab = RACINE / "modele-article.html"
if gab.is_file():
    reste = gab.read_text(encoding="utf-8").count("{{")
    dire(reste == 0, "modele-article.html prêt" if reste == 0
         else f"modele-article.html : {reste} jeton(s) restant(s), relance initialiser.py")
else:
    dire(False, "modele-article.html absent")

dire((RACINE / "suivi-articles.md").is_file(), "suivi-articles.md présent")

# --- Dépendances Python ---
for module, pour, pip in [
    ("PIL", "generer-image.py", "pillow"),
    ("requests", "search-console.py", "requests"),
    ("jwt", "search-console.py (mode compte de service)", "pyjwt[crypto]"),
]:
    try:
        importlib.import_module(module)
        dire(True, f"module {module} disponible ({pour})")
    except ImportError:
        dire(False, f"module {module} manquant pour {pour} — « pip install {pip} »")

# --- Polices pour la couverture ---
polices = [
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
    "/usr/share/fonts/truetype/freefont/FreeSansBold.ttf",
]
dire(any(Path(p).exists() for p in polices),
     "police TrueType trouvée pour la couverture"
     if any(Path(p).exists() for p in polices)
     else "aucune police TrueType : « apt-get install fonts-dejavu-core »")

# --- Secrets : on teste l'existence, jamais la valeur ---
for var in ("WP_USER", "WP_APP_PASSWORD"):
    dire(bool(os.environ.get(var)),
         f"{var} définie" if os.environ.get(var)
         else f"{var} absente de l'environnement (nécessaire pour publier)")

gsc = any(os.environ.get(v) for v in
          ("GSC_RELAY_URL", "GSC_SERVICE_ACCOUNT_JSON", "GSC_KEY_FILE"))
dire(True, "Search Console configurée" if gsc
     else "Search Console non configurée — dégradé, pas bloquant (voir SEARCH-CONSOLE.md)")

# --- Accès WordPress ---
if EXEMPLE:
    dire(False, "test d'accès WordPress ignoré : site.json n'est pas encore rempli. "
                "Lancer ce test avec le domaine d'exemple enverrait tes identifiants "
                "WordPress à un domaine qui n'est pas le tien.")
elif not (os.environ.get("WP_USER") and os.environ.get("WP_APP_PASSWORD")):
    dire(False, "test d'accès WordPress ignoré : identifiants absents")
else:
    import base64
    import urllib.error
    import urllib.request
    jeton = base64.b64encode(
        f"{os.environ['WP_USER']}:{os.environ['WP_APP_PASSWORD']}".encode()
    ).decode()
    req = urllib.request.Request(
        f"{API}/users/me?context=edit",
        headers={"Authorization": f"Basic {jeton}"},
    )
    try:
        with urllib.request.urlopen(req, timeout=30) as rep:
            dire(rep.status == 200, f"API WordPress : HTTP {rep.status}")
    except urllib.error.HTTPError as exc:
        dire(False, f"API WordPress : HTTP {exc.code} — identifiants ou droits "
                    "insuffisants (il faut un mot de passe d'application, "
                    "et un compte capable d'écrire du HTML non filtré)")
    except Exception as exc:
        dire(False, f"API WordPress injoignable : {exc.__class__.__name__}")

# --- CTA ---
hotes = hotes_produits()
dire(bool(hotes), f"produits déclarés : {', '.join(hotes)}" if hotes
     else "aucun produit dans site.json : les CTA ne seront pas contrôlés")

print("Vérification de l'installation\n")
for m in ok:
    print(f"  OK       {m}")
for m in soucis:
    print(f"  A FAIRE  {m}")
print(f"\nBilan : {len(ok)} point(s) prêt(s), {len(soucis)} à traiter.")
sys.exit(1 if soucis else 0)
