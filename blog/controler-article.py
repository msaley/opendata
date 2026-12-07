#!/usr/bin/env python3
"""Contrôle automatique d'un article avant publication.

Usage :
    python3 -I controler-article.py articles/2026-01-15-mon-slug.html \
        --mot-cle "mon mot-clé" [--sans-reseau]

C'EST LA PIÈCE MAÎTRESSE DU SYSTÈME. Elle décide, seule, si l'article part en
ligne : zéro erreur → publication, au moins une erreur → brouillon. Ce choix
est délibéré. Le modèle qui rédige l'article est aussi celui qui le relit ;
une note qu'il s'attribue ne peut donc pas servir de garde-fou — il suffirait
de se mettre un point de plus. Un contrôle exécutable, lui, ne se négocie pas.

Tout renforcement de la barrière passe par un contrôle ajouté ICI, jamais par
un seuil auto-évalué dans la consigne.

Vérifications :
  1.  Balises <div> équilibrées.
  2.  Icônes <use href="#…"> toutes définies dans le sprite.
  3.  Chaque bloc JSON-LD passe json.loads, et les deux types attendus (Article, FAQPage) existent.
  4.  FAQ visible = FAQ du JSON-LD, mot pour mot.
  5.  Aucune expression interdite, aucun concurrent cité.
  6.  Mentions obligatoires présentes.
  7.  Aucune section plus longue que la limite sans sous-titre.
  8.  Longueur totale dans la cible.
  9.  Occurrences du mot-clé dans la cible, dont une dans les 100 premiers mots.
  10. Gabarit respecté (conteneur, <style>, H2 à icône).
  11. Couverture au format imposé.
  12. target="_blank" toujours accompagné de rel="noopener".
  13. Chaque lien interne répond 200.
  14. Chaque lien de CTA répond 200 (sous-domaines compris).

Sortie : rapport lisible, et code 1 si au moins un contrôle bloquant échoue.
"""

import argparse
import html
import json
import re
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


from config import ART, CONTRAINTES, DOMAINE, CFG, hotes_produits

INTERDITS = [m.lower() for m in CONTRAINTES.get("expressions_interdites", [])]
CONCURRENTS = [c.lower() for c in CONTRAINTES.get("concurrents", [])]
MENTIONS = [tuple(m) for m in CONTRAINTES.get("mentions_obligatoires", [])]

MOTS_MIN, MOTS_MAX = ART["mots_min"], ART["mots_max"]
SECTION_MAX = ART["section_max"]
KW_MIN, KW_MAX = ART["mot_cle_min"], ART["mot_cle_max"]
LIENS_MIN, LIENS_MAX = ART["liens_internes_min"], ART["liens_internes_max"]
FAQ_MIN, FAQ_MAX = ART["faq_min"], ART["faq_max"]
CONTENEUR = ART["classe_conteneur"]
COUV_L = CFG["couverture"]["largeur"]
COUV_H = CFG["couverture"]["hauteur"]
AGENT = f"{CFG['site']['nom'].lower().replace(' ', '-')}-qa"


class Rapport:
    def __init__(self):
        self.erreurs, self.avertissements, self.ok = [], [], []

    def erreur(self, msg):
        self.erreurs.append(msg)

    def avert(self, msg):
        self.avertissements.append(msg)

    def valide(self, msg):
        self.ok.append(msg)

    def afficher(self):
        for m in self.ok:
            print(f"  OK       {m}")
        for m in self.avertissements:
            print(f"  ATTENTION {m}")
        for m in self.erreurs:
            print(f"  ERREUR   {m}")
        print()
        print(
            f"Bilan : {len(self.ok)} validé(s), "
            f"{len(self.avertissements)} avertissement(s), "
            f"{len(self.erreurs)} erreur(s)."
        )
        return 1 if self.erreurs else 0


def sans_balises(fragment):
    fragment = re.sub(r"(?is)<(script|style|svg).*?</\1>", " ", fragment)
    fragment = re.sub(r"(?s)<!--.*?-->", " ", fragment)
    fragment = re.sub(r"(?s)<[^>]+>", " ", fragment)
    return re.sub(r"\s+", " ", html.unescape(fragment)).strip()


def corps(doc):
    """Contenu visible : uniquement le conteneur d'article.

    La signature (`p.byline`) en est retirée : c'est une métadonnée d'auteur et
    de date, pas du contenu rédactionnel. La compter fausserait le nombre de
    mots comme la règle des sections.
    """
    m = re.search(rf'(?s)<div class="{CONTENEUR}">(.*)</div>', doc)
    body = m.group(1) if m else doc
    return re.sub(r'(?s)<p class="byline">.*?</p>', "", body)


def check_divs(doc, r):
    ouvrants = len(re.findall(r"(?i)<div\b", doc))
    fermants = len(re.findall(r"(?i)</div>", doc))
    if ouvrants == fermants:
        r.valide(f"Balises <div> équilibrées ({ouvrants} paires).")
    else:
        r.erreur(f"<div> déséquilibrées : {ouvrants} ouvrants, {fermants} fermants.")


def check_icones(doc, r):
    definies = set(re.findall(r'<symbol[^>]+id="([^"]+)"', doc))
    utilisees = set(re.findall(r'<use[^>]+href="#([^"]+)"', doc))
    manquantes = utilisees - definies
    if manquantes:
        r.erreur(f"Icônes utilisées mais absentes du sprite : {sorted(manquantes)}")
    else:
        r.valide(f"{len(utilisees)} icône(s) utilisée(s), toutes définies.")
    inutiles = definies - utilisees
    if inutiles:
        r.avert(f"Icônes définies mais jamais utilisées : {sorted(inutiles)}")


def check_jsonld(doc, r):
    blocs = re.findall(r'(?s)<script type="application/ld\+json">(.*?)</script>', doc)
    if not blocs:
        r.erreur("Aucun bloc JSON-LD trouvé.")
        return None
    types, faq = [], None
    for i, bloc in enumerate(blocs, 1):
        try:
            data = json.loads(bloc)
        except json.JSONDecodeError as exc:
            r.erreur(f"JSON-LD n°{i} invalide : {exc}")
            continue
        types.append(data.get("@type"))
        if data.get("@type") == "FAQPage":
            faq = data
    for attendu in ("Article", "FAQPage"):
        if attendu in types:
            r.valide(f"JSON-LD {attendu} présent et valide.")
        else:
            r.erreur(f"JSON-LD {attendu} manquant.")
    return faq


def check_faq(doc, faq, r):
    visibles = [
        sans_balises(q) for q in re.findall(r"(?s)<summary[^>]*>(.*?)</summary>", doc)
    ]
    if not (FAQ_MIN <= len(visibles) <= FAQ_MAX):
        r.avert(
            f"{len(visibles)} question(s) visible(s) ; "
            f"{FAQ_MIN} à {FAQ_MAX} attendues."
        )
    if faq is None:
        return
    jsonq = [
        q.get("name", "").strip()
        for q in faq.get("mainEntity", [])
        if isinstance(q, dict)
    ]
    if len(visibles) != len(jsonq):
        r.erreur(
            f"FAQ : {len(visibles)} question(s) visible(s) contre "
            f"{len(jsonq)} dans le JSON-LD."
        )
        return
    ecarts = [(v, j) for v, j in zip(visibles, jsonq) if v != j]
    if ecarts:
        for v, j in ecarts:
            r.erreur(f'FAQ non identique : visible "{v}" / JSON-LD "{j}"')
    else:
        r.valide(f"FAQ cohérente : {len(jsonq)} question(s) identiques au JSON-LD.")


def check_interdits(texte, r):
    bas = texte.lower()
    trouves = [m for m in INTERDITS if m in bas]
    if trouves:
        r.erreur(f"Expression(s) interdite(s) : {trouves}")
    elif INTERDITS:
        r.valide("Aucune expression interdite.")
    cites = [c for c in CONCURRENTS if c in bas]
    if cites:
        r.erreur(f"Concurrent(s) cité(s) dans l'article : {cites}")
    elif CONCURRENTS:
        r.valide("Aucun concurrent cité.")


def check_mentions(texte, r):
    bas = texte.lower()
    for sonde, libelle in MENTIONS:
        if sonde.lower() in bas:
            r.valide(f"Mention présente : « {libelle} ».")
        else:
            r.erreur(f"Mention obligatoire absente : « {libelle} ».")


def check_sections(body, r):
    # Un <summary> de FAQ est fonctionnellement un sous-titre : il ouvre une
    # section courte et autonome, au même titre qu'un H3.
    morceaux = re.split(r"(?i)<(?:h[23]|summary)[^>]*>", body)[1:]
    pire = 0
    for bloc in morceaux:
        n = len(sans_balises(bloc).split())
        pire = max(pire, n)
        if n > SECTION_MAX:
            r.erreur(
                f"Section de {n} mots sans sous-titre (> {SECTION_MAX}) : "
                f"{sans_balises(bloc)[:60]}…"
            )
    if pire and pire <= SECTION_MAX:
        r.valide(f"Section la plus longue : {pire} mots (limite {SECTION_MAX}).")


def check_longueur(texte, r):
    n = len(texte.split())
    if MOTS_MIN <= n <= MOTS_MAX:
        r.valide(f"Longueur : {n} mots.")
    else:
        r.erreur(f"Longueur hors cible : {n} mots (attendu {MOTS_MIN}-{MOTS_MAX}).")


def check_motcle(texte, motcle, r):
    if not motcle:
        r.avert("Mot-clé principal non fourni (--mot-cle) : comptage ignoré.")
        return
    n = len(re.findall(re.escape(motcle), texte, flags=re.I))
    if KW_MIN <= n <= KW_MAX:
        r.valide(f"Mot-clé « {motcle} » : {n} occurrence(s).")
    else:
        r.erreur(
            f"Mot-clé « {motcle} » : {n} occurrence(s) "
            f"(attendu {KW_MIN} à {KW_MAX})."
        )
    # Attention : le TL;DR précède l'introduction, donc il compte dans ces
    # 100 premiers mots. C'est la cause la plus fréquente d'échec ici.
    intro = " ".join(texte.split()[:100]).lower()
    if motcle.lower() in intro:
        r.valide("Mot-clé présent dans les 100 premiers mots.")
    else:
        r.erreur("Mot-clé absent des 100 premiers mots.")


def check_gabarit(doc, r):
    if re.search(rf'<div class="{CONTENEUR}"', doc):
        r.valide(f'Conteneur <div class="{CONTENEUR}"> présent.')
    else:
        r.erreur(
            f'Conteneur <div class="{CONTENEUR}"> absent : '
            "la mise en page ne s'appliquera pas."
        )
    if re.search(rf"(?s)<style>.*?\.{CONTENEUR}\s*\{{", doc):
        r.valide("Bloc <style> du gabarit présent.")
    else:
        r.erreur("Bloc <style> absent ou incomplet : recopie celui de modele-article.html.")
    h2 = re.findall(r"<h2[^>]*>", doc)
    sans_ico = [h for h in h2 if "with-ico" not in h]
    if h2 and not sans_ico:
        r.valide(f'Les {len(h2)} H2 portent class="with-ico".')
    elif sans_ico:
        r.avert(f'{len(sans_ico)} H2 sans class="with-ico" (convention du site).')


def check_couverture(doc, r):
    m = re.search(r'<img[^>]*class="article-cover"[^>]*>', doc)
    if not m:
        r.avert('Pas d\'image de couverture (<img class="article-cover">).')
        return
    tag = m.group(0)
    src = re.search(r'src="([^"]+)"', tag)
    if src and not src.group(1).lower().endswith(".webp"):
        r.erreur(f"Couverture hors format : attendu .webp, trouvé {src.group(1)}")
    else:
        r.valide("Couverture en WebP.")
    w = re.search(r'width="(\d+)"', tag)
    h = re.search(r'height="(\d+)"', tag)
    if w and h and (int(w.group(1)), int(h.group(1))) == (COUV_L, COUV_H):
        r.valide(f"Couverture déclarée en {COUV_L}x{COUV_H}.")
    else:
        r.erreur(
            f"Dimensions de couverture incorrectes : attendu "
            f"width={COUV_L} height={COUV_H}, trouvé "
            f"{w.group(1) if w else '?'}x{h.group(1) if h else '?'}."
        )


def check_rel(doc, r):
    manques = []
    for tag in re.findall(r"<a\b[^>]*>", doc):
        href = re.search(r'href="([^"]+)"', tag)
        if not href or not href.group(1).startswith("http"):
            continue
        if 'target="_blank"' in tag and 'rel="noopener"' not in tag:
            manques.append(href.group(1))
    if manques:
        r.erreur(f'target="_blank" sans rel="noopener" : {manques}')
    else:
        r.valide('Tous les liens _blank portent rel="noopener".')


def tester(urls, r, etiquette, sans_reseau):
    if sans_reseau:
        r.avert(f"Vérification HTTP ignorée (--sans-reseau) pour {len(urls)} {etiquette}.")
        return
    for url in urls:
        req = urllib.request.Request(url, method="GET", headers={"User-Agent": AGENT})
        try:
            with urllib.request.urlopen(req, timeout=25) as resp:
                if resp.status == 200:
                    r.valide(f"{etiquette} 200 : {url}")
                else:
                    r.erreur(f"{etiquette} {resp.status} : {url}")
        except urllib.error.HTTPError as exc:
            r.erreur(f"{etiquette} {exc.code} : {url}")
        except Exception as exc:  # réseau indisponible, TLS, timeout…
            r.erreur(f"{etiquette} injoignable ({exc.__class__.__name__}) : {url}")


def check_liens(doc, r, sans_reseau):
    motif = rf'href="(https://(?:www\.)?{re.escape(DOMAINE)}[^"#]*)"'
    liens = sorted(set(re.findall(motif, doc)))
    if not liens:
        r.erreur(f"Aucun lien interne vers {DOMAINE}.")
        return
    if not LIENS_MIN <= len(liens) <= LIENS_MAX:
        r.avert(
            f"{len(liens)} lien(s) interne(s) distinct(s) ; "
            f"{LIENS_MIN} à {LIENS_MAX} attendus."
        )
    tester(liens, r, "Lien interne", sans_reseau)


def check_cta(doc, r, sans_reseau):
    """Les CTA vivent sur des sous-domaines, que check_liens ignore.

    Sa regex ne couvre que le domaine principal. Sur le site d'origine de ce
    kit, app.… et formation.… n'étaient donc jamais testés — et un lien de CTA
    mort est resté en ligne dans quatre articles pendant deux semaines, parce
    que l'URL fonctionnait avec « www. » et pas sans. D'où ce contrôle séparé,
    qui liste explicitement les hôtes des produits.
    """
    hotes = hotes_produits()
    if not hotes:
        r.avert("Aucun produit défini dans site.json : contrôle des CTA ignoré.")
        return
    motif = r'href="(https://(?:' + "|".join(re.escape(h) for h in hotes) + r')[^"#]*)"'
    liens = sorted(set(re.findall(motif, doc)))
    if not liens:
        r.erreur(f"Aucun lien de CTA vers {', '.join(hotes)}.")
        return
    if len(liens) < min(2, len(hotes)):
        r.avert(f"{len(liens)} cible(s) de CTA distincte(s) ; {len(hotes)} attendues.")
    tester(liens, r, "CTA", sans_reseau)


def main():
    ap = argparse.ArgumentParser(description="Contrôle qualité d'un article.")
    ap.add_argument("fichier", type=Path)
    ap.add_argument("--mot-cle", default="", dest="mot_cle")
    ap.add_argument("--sans-reseau", action="store_true")
    args = ap.parse_args()

    if not args.fichier.exists():
        print(f"Fichier introuvable : {args.fichier}", file=sys.stderr)
        return 2

    doc = args.fichier.read_text(encoding="utf-8")
    # Les commentaires HTML ne sont pas du contenu : un exemple de <div> ou de
    # JSON-LD commenté ne doit déclencher ni déséquilibre ni erreur de parsing.
    doc = re.sub(r"(?s)<!--.*?-->", "", doc)
    body = corps(doc)
    texte = sans_balises(body)

    print(f"Contrôle de {args.fichier}\n")
    r = Rapport()
    check_divs(doc, r)
    check_icones(doc, r)
    faq = check_jsonld(doc, r)
    check_faq(doc, faq, r)
    check_interdits(texte, r)
    check_mentions(texte, r)
    check_sections(body, r)
    check_longueur(texte, r)
    check_motcle(texte, args.mot_cle, r)
    check_gabarit(doc, r)
    check_couverture(doc, r)
    check_rel(doc, r)
    check_liens(doc, r, args.sans_reseau)
    check_cta(doc, r, args.sans_reseau)
    return r.afficher()


if __name__ == "__main__":
    sys.exit(main())
