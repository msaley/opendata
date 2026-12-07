# Kit de publication OpenData : un article de blog toutes les deux semaines

Adapté du kit ELOONY pour **opendata.ac** (WordPress / Elementor, thème Consalt).
Un article le **1er et le 15 de chaque mois à 6h47**, sur la data, la BI, les ERP,
l'IA, la formation et la digitalisation au Niger et en Afrique de l'Ouest.
**Publication automatique** quand le contrôle passe sans erreur (décidé le 7 décembre 2026) ; sinon brouillon.

## Ce qui a changé par rapport au kit ELOONY

| Point | ELOONY | OpenData |
|---|---|---|
| Cadence | mardi et vendredi | 1er et 15 du mois (cron `47 6 1,15 * *`) |
| Longueur | 1 000 à 1 600 mots | 1 200 à 1 800 mots |
| Faits | filet à vaisselle | `faits-produits.md` : société, pôles, références, Eduka |
| Mots du public | verbatims clientes | questions réelles des décideurs (fichier à alimenter, rien d'inventé) |
| Couleurs | bordeaux / beige | bleu nuit `#00294B` / orange `#FF9800` |
| CTA | filet ELOONY | Services, Formations, Eduka (démonstration) |
| Images | — | photos de professionnels d'origine africaine privilégiées, source créditée |
| Auteur | Leya | Équipe OpenData |

## Fichiers

- `site.json` — seul fichier de configuration. Relancer `python3 -I initialiser.py` après toute modification.
- `PROMPT.md`, `TACHE-PLANIFIEE.md`, `modele-article.html` — générés, ne pas éditer.
- `PROMPT.modele.md`, `TACHE-PLANIFIEE.modele.md`, `modele-article.modele.html` — sources.
- `faits-produits.md`, `verbatims-clientes.md`, `suivi-articles.md` — mémoire éditoriale.
- `controler-article.py`, `publier-article.py`, `generer-image.py`, `search-console.py` — scripts.
- `settings.json.exemple` — règle de permission à coller toi-même dans `.claude/settings.json`.

## À confirmer avant de lancer

1. **Auteur** : « Équipe OpenData » (nom affiché sur le site). Page profil = `/a-propos/`.
2. **Dépôt Git** : `msaley/opendata` dans `site.json` : créé (privé).
3. **Cadence** : 1er et 15 du mois, 6h47 (`planification.cron`).
4. **Catégories WordPress** existantes : Business Intelligence, ERP, Digitalisation, Formation.
5. **Plugin SEO** : le site a All in One SEO, pas Yoast ; la meta description passe par l'extrait.
6. **Pare-feu OVH** : des appels API trop rapprochés déclenchent un blocage temporaire ; le kit fait peu d'appels, mais à surveiller.

## Mise en place, dans l'ordre

1. Copier le dossier dans le dépôt sous `blog/`.
2. Secrets : mot de passe d'application WordPress, dans les variables d'environnement de Claude Code (`WP_USER`, `WP_APP_PASSWORD`). **Jamais dans le dépôt, jamais dans le chat.**
   Le compte doit pouvoir écrire du HTML non filtré, sinon WordPress retire le style et le JSON-LD sans le dire (le script le détecte).
3. `pip install pillow requests "pyjwt[crypto]"` puis `python3 -I initialiser.py` et `python3 -I verifier-installation.py`.
4. Premier article à la main, étape par étape, pour voir ce qui ne colle pas.
5. Fusionner `settings.json.exemple` dans `.claude/settings.json` (à faire par toi).
6. Seulement après, créer la tâche planifiée avec `TACHE-PLANIFIEE.md`, en « session persistante ».

## Tester / non testé

Testé ici : génération des fichiers sans jeton résiduel, syntaxe des 7 scripts, couverture WebP 1020×740, contrôle qualité (le gabarit échoue comme prévu, ce n'est pas un article).
Non testé : `publier-article.py` et `verifier-installation.py` (ils appellent ton WordPress avec tes identifiants), la connexion Search Console (`SEARCH-CONSOLE.md` cite des fichiers Apps Script absents du kit d'origine : optionnel, à ignorer pour l'instant).

## Règles pour l'assistant qui installe

Ne jamais afficher `WP_APP_PASSWORD`. Ne jamais écrire `.claude/settings.json`.
Ne jamais lancer un script touchant WordPress tant que `site.json` n'est pas confirmé par l'utilisatrice. `--publier` uniquement depuis la tâche planifiée, selon `PROMPT.md` étape 7.
Si un contrôle ne colle pas au site, modifier le contrôle (et le dire), pas l'article.
