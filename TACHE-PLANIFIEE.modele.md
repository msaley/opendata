# Prompt de la tâche planifiée

À créer dans Claude comme **tâche planifiée liée à une session persistante**
(et non « nouvelle session à chaque fois » : la session garde la mémoire des
arbitrages des passages précédents).

Cron : `CRON_TZ={{FUSEAU}} {{CRON}}` — soit le 1er et le 15 de chaque mois à {{HEURE}} (environ toutes les deux semaines).

Garde une minute « bizarre » comme 47 : les tâches planifiées à l'heure pile
s'empilent côté serveur et se retrouvent retardées.

---

Texte à coller dans le champ du prompt :

```
Nouvel article pour {{DOMAINE}}.

{{AUTEUR_NOM}} a autorisé cette routine : rédiger l'article, pousser sur la
branche `{{BRANCHE}}`, et **créer un BROUILLON** sur WordPress. Elle ne
l'autorise PAS à publier : chaque article est validé par {{AUTEUR_NOM}} avant
mise en ligne.

Déroulé :
1. `git pull origin {{BRANCHE}}`
2. Lis `{{DOSSIER}}/PROMPT.md` et suis-le intégralement, étapes 0 à 8.

**`{{DOSSIER}}/PROMPT.md` est la seule source de vérité** (statut, barrières de
qualité, structure HTML, règles éditoriales). En cas de divergence, c'est le
fichier qui fait foi.

**Statut : toujours brouillon.** Ne passe jamais `--publier`. Si le contrôle
échoue, le brouillon est créé quand même et tu écris en première ligne ce qui
a bloqué.

Interdits en toutes circonstances :
- publier, programmer ou modifier un article existant, supprimer un média ;
- toucher aux prix, au stock ou aux fiches produits ;
- ouvrir une pull request ;
- afficher, écrire ou journaliser la valeur de `WP_APP_PASSWORD`.

Rappels :
- Le bloc de style et le sprite SVG de `{{DOSSIER}}/modele-article.html` sont
  extraits verbatim d'un article publié : recopie-les tels quels, ne réécris
  jamais le CSS. Respecte la structure de l'étape 4.
- `{{DOSSIER}}/search-console.py` échouera tant que Google Search Console n'est
  pas configuré : c'est attendu et sans gravité, continue avec les autres
  signaux de l'étape 2.
- Ne refais aucun sujet déjà listé dans `{{DOSSIER}}/suivi-articles.md`, ni un
  quasi-doublon. Ajoute une ligne au tableau, et alimente la file d'attente des
  sujets repérés.
- Personne ne surveille l'exécution : ne pose aucune question, décide, et
  explique tes décisions dans le compte rendu.
- Si le dépôt a disparu de cette session, ne fabrique rien : arrête-toi et
  signale-le.

Compte rendu final, court : **statut réel en première ligne** (« brouillon créé » avec le lien
d'aperçu, ou « blocage » avec la raison), puis titre, slug,
meta description, mots-clés, sources à l'origine du sujet, note /20 justifiée,
et les points à vérifier.
```

---

## Pourquoi ce prompt est si court

Toute la substance est dans le fichier du dépôt, pas ici. Un prompt de tâche
planifiée n'est pas versionné : on ne peut pas voir ce qui a changé, ni revenir
en arrière, ni le relire en diff. Si les règles vivent aux deux endroits, elles
divergent en deux semaines et plus personne ne sait laquelle s'applique.

D'où la phrase « en cas de divergence, c'est le fichier qui fait foi » : elle
règle le conflit par avance.
