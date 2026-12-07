# Connecter Google Search Console

Objectif : remplacer l'estimation éditoriale du potentiel d'un sujet par les
vraies données de requêtes de <ton-domaine>.

Il n'existe pas de connecteur Claude pour Search Console. Deux voies sont
possibles ; **la première est celle en place**.

| | Relais Apps Script | Compte de service |
|---|---|---|
| Clé privée dans l'environnement Claude | **non** | oui |
| Secret détenu par Claude | une URL + un jeton | une clé RSA |
| En cas de fuite | lecture des stats d'un seul site | idem, mais la clé est réutilisable ailleurs |
| Révocation | nouveau déploiement, 10 s | rotation de clé, 30 s |
| Mise en place | ~15 min | ~10 min |

---

# Voie 1 — Relais Apps Script (en place)

Un script déployé dans **ton compte Google** interroge Search Console avec ton
autorisation, via `ScriptApp.getOAuthToken()`. Il n'existe aucune clé privée.
Il s'exécute sur les serveurs de Google : **il répond même ordinateur éteint.**

Côté Claude, on ne détient qu'une URL et un jeton partagé. Les deux sont
révocables en quelques secondes et ne servent qu'à lire les statistiques d'une
seule propriété.

Fichiers : `blog/apps-script/Code.gs`, `blog/apps-script/appsscript.json`.

## 1. Créer le projet Apps Script

1. Ouvre https://script.google.com/ → **Nouveau projet**. Nomme-le `Relais Search Console`.
2. Remplace le contenu de `Code.gs` par celui de `blog/apps-script/Code.gs`.
3. Affiche le manifeste : **Paramètres du projet** (roue dentée) → coche
   **Afficher le fichier manifeste « appsscript.json »**.
4. Remplace le contenu d'`appsscript.json` par celui de
   `blog/apps-script/appsscript.json`. Il déclare les deux seules autorisations
   nécessaires : `webmasters.readonly` (lecture Search Console) et
   `script.external_request` (appels sortants).

## 2. Déclarer le jeton et la propriété

Toujours dans **Paramètres du projet**, section **Propriétés du script**,
ajoute deux propriétés. Elles vivent côté Google, jamais dans le code, donc
jamais dans le dépôt.

| Propriété | Valeur |
|---|---|
| `JETON` | une chaîne aléatoire d'au moins 32 caractères, que tu génères toi-même |
| `SITE_URL` | `sc-domain:<ton-domaine>` |

Pour générer le jeton, par exemple : `openssl rand -base64 32`.

**Épingler `SITE_URL` est une sécurité volontaire.** Le script refuse toute
autre propriété, y compris si l'appelant en demande une dans l'URL. Même si
l'URL de déploiement et le jeton fuitaient, personne ne pourrait lire une autre
propriété de ton compte Search Console.

## 3. Autoriser et tester dans l'éditeur

1. Dans la liste des fonctions, choisis **`tester`** puis **Exécuter**.
2. Google affiche l'écran d'autorisation. Le projet n'étant pas vérifié, passe
   par **Paramètres avancés → Accéder à « Relais Search Console »**. C'est
   normal : tu autorises ton propre script.
3. Ouvre le **Journal d'exécution**. Tu dois voir : `JETON configuré : oui`,
   la liste des propriétés accessibles, et un test sur 7 jours.
   Le jeton n'est jamais écrit dans les journaux, seulement sa longueur.

## 4. Déployer en application web

**Déployer → Nouveau déploiement → Type : Application web**, avec exactement :

- **Exécuter en tant que : Moi** — c'est ce qui permet au script de fonctionner
  sans toi, ordinateur éteint.
- **Qui a accès : Tout le monde** — obligatoire pour un appel automatisé. La
  protection ne vient pas de Google mais du jeton : sans lui, le script répond
  `Jeton invalide.`

Copie l'**URL de l'application web**, qui se termine par `/exec`.

À chaque modification du code, il faut **créer un nouveau déploiement** (ou
gérer les versions) pour que le changement prenne effet.

## 5. Configurer l'environnement Claude

Dans les réglages de l'environnement (menu de l'environnement cloud dans la
barre de titre, puis **Edit**) :

**a. Variables** — ajoute :

| Variable | Valeur |
|---|---|
| `GSC_RELAY_URL` | l'URL `/exec` du déploiement |
| `GSC_RELAY_TOKEN` | le même jeton que la propriété `JETON` |

Si la section **Network secrets** (ou **API credentials**) est proposée, mets-y
`GSC_RELAY_TOKEN` : la valeur reste alors hors de portée de la session.

**b. Accès réseau** — ajoute aux domaines autorisés :

- `script.google.com`
- `script.googleusercontent.com` (Apps Script y redirige la réponse ; sans lui,
  l'appel échoue après la redirection)

`oauth2.googleapis.com` et `searchconsole.googleapis.com` ne servent plus qu'au
mode de repli. Tu peux les laisser ou les retirer.

Les variables `GSC_SERVICE_ACCOUNT_JSON` et `GSC_SITE_URL` sont inutiles dans ce
mode : le relais choisit lui-même la propriété.

## 6. Vérifier

```bash
python3 -I search-console.py verifier
```

Attendu : `Connexion réussie (mode : relais).` puis la propriété, marquée
`<= utilisée`.

## Révoquer

- **Changer le jeton** : modifie la propriété `JETON`, puis `GSC_RELAY_TOKEN`.
- **Couper l'accès** : **Déployer → Gérer les déploiements → Archiver**. L'URL
  cesse immédiatement de répondre.
- **Tout retirer** : supprime le projet Apps Script. L'autorisation Google
  disparaît avec lui.

## Tests hors ligne du relais

```bash
node blog/apps-script/test-relais.cjs
```

14 tests, sans aucun appel réseau : contrôle du jeton (y compris un faux jeton
de la bonne longueur), épinglage de la propriété, refus des dimensions et des
dates invalides, plafonnement du nombre de lignes, messages de configuration
manquante. À relancer après toute modification de `Code.gs`.

---

# Voie 2 — Compte de service (repli)

Conservée dans le script au cas où le relais poserait problème. Elle exige une
clé privée Google dans l'environnement.

1. Console Google Cloud → projet → active l'API Search Console → **IAM →
   Comptes de service → Créer**. N'accorde aucun rôle au niveau du projet.
2. Onglet **Clés → Ajouter une clé → JSON**. Le fichier téléchargé est un secret.
3. Search Console → **Paramètres → Utilisateurs et autorisations** → ajoute
   l'adresse du compte de service, droit **Restreint** (lecture seule).
4. Variables d'environnement : `GSC_SERVICE_ACCOUNT_JSON` (contenu du JSON) et
   `GSC_SITE_URL`. Domaines autorisés : `oauth2.googleapis.com` et
   `searchconsole.googleapis.com`.

La clé ne doit jamais être commitée : `.gitignore` bloque `*service-account*.json`,
`*gsc-key*.json` et `blog/*.key.json`.

---

# Utilisation

```bash
# La commande utile pour choisir un sujet.
python3 -I search-console.py opportunites --jours 90

# Toutes les requêtes, triées par impressions.
python3 -I search-console.py requetes --jours 90 --limite 100

# Performance par page.
python3 -I search-console.py pages --jours 90
```

## Comment lire « opportunites »

La commande retient les requêtes ayant au moins 30 impressions et une position
moyenne entre 5 et 30, puis les classe par `impressions x (position - 4) / 26`.

Traduction : **Google montre déjà le site sur ces requêtes, mais mal placé.** La
demande est prouvée par les impressions, la marge de progression est réelle.
Ce sont de meilleurs sujets qu'un choix à l'intuition, parce qu'ils viennent de
recherches que de vraies personnes ont tapées pour arriver chez toi.

Deux lectures par ligne :
- **aucun article ne couvre la requête** → écrire un article dédié ;
- **un article la couvre mais plafonne** → le renforcer plutôt que d'écrire un
  quasi-doublon, et le signaler dans le compte rendu.

## Limites

- Search Console a environ **2 jours de latence** : le script s'arrête à J-2.
- Les données ne couvrent que les requêtes où le site **apparaît déjà**. Un
  sujet totalement neuf n'y figure pas : les signaux 3 à 5 de `PROMPT.md`
  restent nécessaires pour sortir du périmètre actuel.
- Aucun volume de recherche absolu : ce sont des impressions sur ton site, pas
  le volume du marché.
