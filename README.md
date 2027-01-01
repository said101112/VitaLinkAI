# VitaLinkAI — Assistant Pré-Hospitalier (Sprint 1)

Prototype académique de chatbot agentique de premiers secours et
d'assistance pré-hospitalière. L'interface accepte des messages en
**français**, **arabe** et **darija**, puis affiche uniquement des contenus
approuvés : documents synthétiques de démonstration et extraits de
recommandations officielles de premiers secours cités avec leur source.

> **Avertissement** : ce projet est un prototype de recherche. Il ne pose
> aucun diagnostic et ne génère aucune instruction médicale : il restitue
> uniquement des extraits approuvés. Il ne contacte pas les secours et ne
> remplace jamais une évaluation par un professionnel de santé. Les numéros
> d'urgence affichés dans l'interface sont des espaces réservés à configurer
> et à vérifier avant toute diffusion.

## Sommaire

- [Architecture](#architecture)
- [Démarrage rapide avec Docker](#démarrage-rapide-avec-docker)
- [Utiliser un Ollama natif](#utiliser-un-ollama-natif)
- [Tester avec un provider distant (Groq, OpenCode, …)](#tester-avec-un-provider-distant-groq-opencode-)
- [Développement local](#développement-local)
- [Tests](#tests)
- [API](#api)
- [Corpus de démonstration](#corpus-de-démonstration)
- [Configuration](#configuration)
- [Principes de sécurité](#principes-de-sécurité)
- [Limites connues](#limites-connues)
- [Structure du dépôt](#structure-du-dépôt)
- [Dépannage](#dépannage)

## Architecture

```text
Navigateur
   │  http://localhost:8080
   ▼
Nginx (point d'entrée unique)
   ├── /        → frontend React (build statique)
   └── /api/    → backend FastAPI (préfixe /api retiré)
                       │
                       ├── Ollama   : classification JSON stricte, locale
                       └── Qdrant   : corpus approuvé (démo + références)
```

- **Backend** : FastAPI, Pydantic v2, workflow déterministe
  (`S0_WELCOME → S1_INTERPRETATION → S2_VALIDATION → S3_SELECTION →
  S4_RESPONSE → S5_END`), LangGraph lorsque disponible, sinon repli
  séquentiel équivalent.
- **NLP** : le fournisseur LLM (Ollama local par défaut ou API compatible
  OpenAI : Groq, OpenCode Console, etc.) reçoit le message dans une enveloppe
  non fiable et doit renvoyer un JSON strict (catégorie, langue, confiance,
  observations, incertitude). Le modèle ne rédige jamais la réponse finale.
- **RAG** : Qdrant applique des filtres stricts
  `scenario + language + version + status` avec les statuts approuvés
  `APPROVED_DEMO` et `APPROVED_REFERENCE`. Aucun document hors corpus ne peut
  être retourné. Les références officielles sont des extraits PDF découpés
  avec attribution de la source et de la page et sont prioritaires sur le
  corpus synthétique lorsqu'elles existent pour le scénario et la langue.
- **Embeddings** : fournisseur `hash` déterministe par défaut (démarrage
  rapide, hors ligne) ou `sentence-transformers` avec `BAAI/bge-m3`
  (optionnel, image plus lourde).
- **Sessions** : stockage en mémoire, TTL configurable (410 après
  expiration), limite de messages par session. Le contexte multi-tour
  (observations explicites `KNOWN`, dernière catégorie connue, langue,
  clarification en attente) est transmis au tour suivant.
- **Frontend** : React 18 + TypeScript + Vite, interface chat-first avec
  barre d'urgence compacte, sidebar repliable (historique local, langue
  FR/AR/Darija), suggestions de départ, rendu Markdown, citations ouvrant un
  panneau source, actions Copier/Réessayer, tiroir Diagnostics et messages
  d'erreur non techniques. Le fournisseur LLM est affiché en lecture seule.

## Démarrage rapide avec Docker

### Prérequis

- Docker Desktop avec Docker Compose v2
- 8 Go de RAM minimum (davantage pour un modèle 14b ; utilisez un modèle
  plus petit sur une machine limitée)
- Optionnel : GPU NVIDIA + NVIDIA Container Toolkit (voir
  `docker-compose.gpu.yml`)

### Étapes

```bash
cp .env.example .env          # PowerShell : Copy-Item .env.example .env
docker compose config
docker compose up --build -d
```

Le premier démarrage construit les images, initialise la collection Qdrant
et ingère automatiquement le corpus de démonstration puis le corpus de
référence officiel généré (`backend/app/data/reference_corpus/`).

Pour tester sans modèle local (clé API distante), passez directement à
[Tester avec un provider distant](#tester-avec-un-provider-distant-groq-opencode-).

Sinon, le modèle Ollama **n'est pas téléchargé automatiquement**. Après le
démarrage, provisionnez-le explicitement :

```bash
# Modèle par défaut du projet (qualité > vitesse)
docker compose exec ollama ollama pull qwen2.5:14b

# Ou un modèle plus léger, en adaptant OLLAMA_MODEL dans .env
docker compose exec ollama ollama pull qwen2.5:3b
```

Puis vérifiez l'état de la pile :

```bash
docker compose ps
curl http://localhost:8080/api/health
```

Ouvrez ensuite **http://localhost:8080**.

> Tant que le modèle n'est pas présent, l'API reste disponible et renvoie
> un repli déterministe sûr. L'interface indique « mode dégradé ».

Commandes utiles :

```bash
docker compose logs -f backend
docker compose logs -f ollama
docker compose down            # arrêt (les volumes sont conservés)
docker compose down -v         # arrêt + suppression des données Qdrant/Ollama
```

### GPU NVIDIA

```bash
docker compose -f docker-compose.yml -f docker-compose.gpu.yml up --build -d
```

## Utiliser un Ollama natif

Si Ollama est déjà installé sur la machine hôte, le service `ollama` du
compose peut être désactivé :

```bash
ollama pull qwen2.5:3b
# Dans .env : OLLAMA_MODEL=qwen2.5:3b
docker compose -f docker-compose.yml -f docker-compose.native-ollama.yml up --build -d
```

Le backend contacte alors `http://host.docker.internal:11434`. Sur Windows,
Ollama écoute par défaut sur `127.0.0.1` uniquement ; pour qu'un conteneur
puisse l'atteindre, démarrez-le avec `OLLAMA_HOST=0.0.0.0` (ou utilisez
l'override Docker standard). N'exposez jamais Ollama sur un réseau non
maîtrisé.

## Tester avec un provider distant (Groq, OpenCode, …)

Le backend accepte tout fournisseur d'API compatible OpenAI pour la seule
étape de classification JSON. Le reste du workflow (validation, filtres
Qdrant, réponses) reste identique et déterministe. Aucun conteneur Ollama
avec modèle n'est alors nécessaire.

### Groq (gratuit, recommandé pour tester)

1. Créez une clé gratuite sur <https://console.groq.com/keys>.
2. Renseignez `.env` (copié depuis `.env.example`) :

```dotenv
LLM_PROVIDER=groq
LLM_API_KEY=gsk_votre_cle
LLM_MODEL=openai/gpt-oss-120b
```

`LLM_BASE_URL` est préréglé sur `https://api.groq.com/openai/v1`. Le plan
gratuit donne accès à `openai/gpt-oss-120b` (modèle 120B, recommandé) et
`openai/gpt-oss-20b`, avec des limites de débit (environ 10 requêtes/minute
et 100 requêtes/jour, 8 000 tokens/minute au 20/12/2026 ; vérifiez
<https://console.groq.com/settings/limits>). `qwen/qwen3.8-27b` est
également proposé en aperçu. Démarrez ensuite la pile sans conteneur Ollama :

```bash
docker compose -f docker-compose.yml -f docker-compose.remote-llm.yml up --build -d
# ou : make up-remote
curl http://localhost:8080/api/health
```

L'override `docker-compose.remote-llm.yml` désactive le service `ollama` et
ne télécharge donc aucun modèle local.

La santé doit indiquer `"llm_provider": "groq"` et
`"services": {"ollama": "available", ...}` (la clé `ollama` désigne le
fournisseur LLM actif). En cas de clé invalide, de modèle absent ou de limite
atteinte, l'API reste disponible et renvoie le repli déterministe.

### OpenCode Console (ex-Zen)

```dotenv
LLM_PROVIDER=opencode
LLM_API_KEY=oc_sk_votre_cle
LLM_MODEL=deepseek-v4.1-flash
```

URL de base préréglée : `https://opencode.ai/inference/openai/v1`
(remplacez-la avec `LLM_BASE_URL` si votre compte utilise un autre chemin).
Les modèles gratuits d'OpenCode ne sont accessibles que depuis l'application
OpenCode (HTTP 403 pour les autres clients) ; utilisez un modèle payant ou un
abonnement Go pour tester depuis ce backend.

### Autre fournisseur compatible OpenAI

```dotenv
LLM_PROVIDER=openai_compatible
LLM_BASE_URL=https://openrouter.ai/api/v1
LLM_MODEL=nom_du_modele
LLM_API_KEY=votre_cle
```

Les variables `GROQ_API_KEY` et `OPENCODE_API_KEY` sont également acceptées à
la place de `LLM_API_KEY` pour les fournisseurs correspondants. La clé n'est
jamais journalisée ni versionnée (`.env` est ignoré par Git).

## Développement local

### Backend

Prérequis : Python 3.11+ (3.10 fonctionne également), Qdrant et Ollama
facultatifs.

```bash
python -m venv .venv
# Windows PowerShell : .venv\Scripts\Activate.ps1
# Linux/macOS : source .venv/bin/activate
pip install -r backend/requirements.txt

# Variables minimales
export OLLAMA_BASE_URL=http://localhost:11434   # PowerShell : $env:OLLAMA_BASE_URL="..."
export QDRANT_URL=http://localhost:6333         # facultatif
export QDRANT_AUTO_INIT=true
export QDRANT_AUTO_INGEST=true
export PYTHONPATH=backend

uvicorn app.main:app --reload --port 8000 --app-dir backend
```

L'API est alors disponible sur `http://localhost:8000` (sans préfixe
`/api`). Initialisation manuelle du corpus :

```bash
python scripts/initialize_qdrant.py
python scripts/ingest_corpus.py
python scripts/ingest_reference_pdfs.py   # régénère le JSONL depuis les PDF puis l'indexe
python scripts/check_environment.py
```

Le corpus de référence déjà généré est stocké dans
`backend/app/data/reference_corpus/reference_corpus.jsonl` ; la commande
`ingest_reference_pdfs.py` n'est nécessaire que pour le reconstruire ou
réindexer les extraits.

### Frontend

```bash
cd frontend
npm install
npm run dev
```

Vite sert l'application sur `http://localhost:5173` et proxifie `/api` vers
`http://localhost:8000`.

## Tests

### Backend (unitaires et intégration en mémoire)

```bash
# Linux/macOS
PYTHONPATH=backend python -m pytest backend/tests -q

# Windows PowerShell
$env:PYTHONPATH="backend"; python -m pytest backend/tests -q
```

Résultat de référence : **148 passed, 3 skipped** (les 3 tests
`integration` sont ignorés par défaut). Les tests utilisent un faux serveur
Ollama, un faux fournisseur OpenAI-compatible (MockTransport) et un Qdrant en
mémoire ; aucun service externe n'est requis.

#### Tests multi-tours (contexte de session)

`backend/tests/test_multiturn.py` documente des exemples fictifs de continuité
du dialogue :

- clarification (« Quelqu'un ne va pas bien. ») puis réponse courte (« bras »)
  qui aboutit à la récupération du document de démonstration ;
- réponse courte neutre en langue qui hérite de la langue de la conversation ;
- observation `UNKNOWN` qui n'écrase jamais un fait `KNOWN` explicitement
  fourni, et aucune observation inventée lors d'une clarification répétée ou
  d'un repli déterministe ;
- même comportement avec le graphe LangGraph et avec le repli séquentiel.

L'état `WorkflowState` transporte `prior_observations`, `prior_category`,
`prior_language`, `awaiting_clarification` et `turn_index`. Seules les
observations explicitement fournies avec le statut `KNOWN` sont conservées
dans la session ; les statuts `UNKNOWN` ne sont jamais transformés en faits.

### Tests live (pile démarrée)

```bash
# Windows PowerShell
$env:INTEGRATION_API_BASE_URL="http://localhost:8080/api"; python -m pytest backend/tests/test_live_integration.py -m integration -q

# Linux/macOS
INTEGRATION_API_BASE_URL=http://localhost:8080/api python -m pytest backend/tests/test_live_integration.py -m integration -q
```

Ces tests vérifient la santé de l'API, la recherche filtrée dans le corpus
et la création de session à travers Nginx.

### Frontend

```bash
cd frontend
npm run build     # tsc --noEmit + vite build
npm test          # Vitest + Testing Library (36 tests)
```

## API

Toutes les routes sont exposées sous `/api` via Nginx (le backend les sert
sans préfixe en direct).

| Méthode | Route | Description |
| --- | --- | --- |
| `GET` | `/api/health` | État détaillé (API, Ollama, Qdrant) |
| `GET` | `/api/health/live` | Sonde de vivacité |
| `POST` | `/api/sessions` | Créer une session (`preferred_language`) |
| `GET` | `/api/sessions/{id}` | Lire une session |
| `GET` | `/api/sessions/{id}/summary` | Résumé des observations |
| `DELETE` | `/api/sessions/{id}` | Supprimer une session |
| `POST` | `/api/sessions/{id}/messages` | Envoyer un message |
| `POST` | `/api/retrieval/search` | Recherche filtrée dans le corpus |
| `GET` | `/api/retrieval/documents` | Lister les documents approuvés |
| `GET` | `/api/docs` | Documentation OpenAPI interactive |

Exemple de message :

```bash
curl -X POST http://localhost:8080/api/sessions \
  -H "Content-Type: application/json" \
  -d '{"preferred_language":"FR"}'

curl -X POST http://localhost:8080/api/sessions/<SESSION_ID>/messages \
  -H "Content-Type: application/json" \
  -d '{"content":"Mon frère saigne abondamment au bras.","preferred_language":"FR"}'
```

La réponse contient la classification, la source
(`RETRIEVED_DEMO`, `RETRIEVED_REFERENCE`, `CLARIFICATION`, `FALLBACK`), le
document approuvé éventuel, le motif de repli, le disclaimer et l'état de la
session.

## Corpus de démonstration

`backend/app/data/demo_corpus/demo_corpus.jsonl` contient **18 documents
synthétiques** (`DEMO-001` à `DEMO-018`) : 6 scénarios × 3 langues (FR, AR,
DARIJA). Tous sont marqués `APPROVED_DEMO` et ne contiennent aucune
instruction médicale réelle.

- Ne jamais ajouter de contenu clinique non validé.
- Ingestion et validation : `python scripts/ingest_corpus.py`.
- Réindexation complète : `python scripts/ingest_corpus.py --recreate`.
- Les documents sont filtrés par scénario, langue, version et statut ; le
  score de similarité est indicatif et n'a aucune valeur médicale.

### Corpus de référence officiel (RAG PDF)

`backend/app/data/reference_corpus/reference_corpus.jsonl` contient les
extraits `REF-001`… générés à partir des PDF placés dans `docs/references/` :

- **IFRC 2020 (FR)** : Inconscience, RCP/respiration anormale, étouffement,
  hémorragies et traumatismes, brûlures, AVC.
- **IFRC 2020 (AR)** : mêmes sections en arabe ; le PDF stocke deux pages
  imprimées par page PDF (moitié droite = page paire, moitié gauche = page
  impaire), extraites dans l'ordre de lecture.
- **DGPC Maroc 2026 (FR)** : hémorragie, victime inconsciente/RCP, positions
  d'attente, arrêt cardiaque.

Les extraits sont marqués `APPROVED_REFERENCE`, versionnés avec le corpus et
cités avec le titre de la source et la page. Les PDF anglais (IFRC/ERC 2025)
ne sont pas indexés car le schéma linguistique ne gère que `FR`, `AR`,
`DARIJA` et `UNKNOWN` ; aucune source officielle darija n'est disponible.
L'extraction arabe est approximative sur certains glyphes du PDF : la source
originale reste la référence.

Pour reconstruire les extraits (nécessite `pymupdf`) :

```bash
python scripts/ingest_reference_pdfs.py --no-index   # génère seulement le JSONL
python scripts/ingest_reference_pdfs.py --recreate --force  # génère et réindexe Qdrant
```

Pour activer les embeddings sémantiques :

```bash
# .env
INSTALL_EMBEDDINGS=true
EMBEDDING_PROVIDER=sentence-transformers
EMBEDDING_MODEL=BAAI/bge-m3
```

puis reconstruisez l'image backend et réingérez le corpus. L'image est
sensiblement plus lourde et le premier téléchargement du modèle peut être
long.

## Configuration

Toutes les variables sont documentées dans `.env.example`. Les principales :

| Variable | Défaut | Rôle |
| --- | --- | --- |
| `APP_PORT` | `8080` | Port d'entrée Nginx |
| `LLM_PROVIDER` | `ollama` | `ollama`, `groq`, `opencode` ou `openai_compatible` |
| `LLM_API_KEY` | — | Clé du fournisseur distant (ou `GROQ_API_KEY` / `OPENCODE_API_KEY`) |
| `LLM_BASE_URL` | préréglage | URL de base OpenAI-compatible (obligatoire si `openai_compatible`) |
| `LLM_MODEL` | préréglage | Identifiant du modèle distant (ex. `openai/gpt-oss-120b`) |
| `LLM_TIMEOUT_SECONDS` | `30` | Délai maximal d'inférence distante |
| `OLLAMA_MODEL` | `qwen2.5:14b` | Modèle de classification (quand `LLM_PROVIDER=ollama`) |
| `OLLAMA_ALT_MODEL` | `qwen2.5:3b` | Modèle léger de secours |
| `OLLAMA_TIMEOUT_SECONDS` | `30` | Délai maximal d'inférence |
| `QDRANT_COLLECTION` | `emergency_demo_corpus` | Collection Qdrant |
| `QDRANT_AUTO_INIT` / `QDRANT_AUTO_INGEST` | `true` | Initialisation au démarrage |
| `EMBEDDING_PROVIDER` | `hash` | `hash` ou `sentence-transformers` |
| `CONFIDENCE_THRESHOLD` | `0.60` | Seuil minimal de classification |
| `MAX_MESSAGE_LENGTH` | `2000` | Longueur maximale d'un message |
| `SESSION_TTL_SECONDS` | `3600` | Durée de vie d'une session |
| `SESSION_MAX_MESSAGES` | `100` | Nombre maximal de messages |
| `VITE_EMERGENCY_CONTACT_NUMBER` | — | Numéro d'urgence prioritaire affiché dans le bandeau (à vérifier avant publication) |
| `VITE_EMERGENCY_CONTACT_PLACEHOLDER` | espace réservé | Texte de repli si aucun numéro n'est configuré |

### Workflow de réponse

1. **Interprétation** : Ollama classe la situation en JSON strict. Pour une
   réponse courte, le contexte de session (faits `KNOWN` déjà explicites,
   catégorie connue, clarification en attente) est fourni comme donnée JSON
   non fiable pour aider l'interprétation, sans jamais inventer de fait.
2. **Validation** : contrôles déterministes (langue, confiance, injection,
   catégorie, incertitude).
3. **Sélection** : recherche Qdrant filtrée sur le scénario et la langue.
4. **Réponse** : le message final est construit par le code, avec
   `disclaimer` et document approuvé éventuel.
5. **Repli** : clarification, document absent, service indisponible ou
   sortie de modèle invalide produisent un message sûr fixe.

## Principes de sécurité

- Le modèle (local ou provider distant) **n'écrit pas** la réponse
  utilisateur : il ne produit qu'un objet de classification validé par
  Pydantic.
- Le prompt système interdit explicitement le diagnostic, la prescription,
  les posologies et les instructions médicales inventées.
- Le contenu utilisateur est encodé comme donnée non fiable ; les consignes
  hostiles détectées déclenchent un repli `PROMPT_INJECTION_SUSPECTED`.
- Seuls les documents `APPROVED_DEMO` ou `APPROVED_REFERENCE` de la bonne
  langue, du bon scénario et de la bonne version peuvent être affichés.
- Aucun numéro d'urgence réel n'est codé en dur : le bandeau utilise un
  espace réservé configurable, à vérifier avant publication.
- L'API reste disponible même si Ollama ou Qdrant sont indisponibles.
- Aucun secret n'est versionné ; `.env` est ignoré par Git.

## Limites connues

- Sessions stockées **en mémoire** : elles ne survivent pas à un redémarrage
  et ne sont pas partagées entre plusieurs workers/instances.
- Le corpus de démonstration reste synthétique et limité à 6 scénarios ; le
  corpus de référence couvre ces scénarios en FR/AR uniquement (pas d'anglais
  ni de darija officiels). Ce n'est pas une base médicale validée.
- Les embeddings `hash` sont lexicaux, non sémantiques ; activez
  `sentence-transformers` pour une meilleure recherche.
- La qualité de classification dépend du modèle choisi (Ollama local ou
  provider distant) et de la langue (la darija reste la plus difficile).
- Pas d'authentification, pas de TLS, pas de chiffrement au repos : ce
  prototype doit rester sur un réseau local de démonstration.
- L'historique des conversations est stocké uniquement dans le
  `localStorage` du navigateur (aucun endpoint serveur de liste des sessions).
- La révélation progressive des réponses est simulée côté client après
  réception de la réponse complète ; l'API n'expose pas encore de streaming
  token par token.
- Le fournisseur LLM est configuré côté serveur et n'est pas modifiable
  depuis l'interface.
- Aucune validation clinique n'a été réalisée.

## Structure du dépôt

```text
backend/
  app/
    agents/        workflow déterministe (LangGraph + repli)
    api/           routes FastAPI et dépendances
    core/          messages, exceptions, sécurité, logs
    data/          corpus de démonstration + corpus de référence officiel
    models/        schémas Pydantic et énumérations
    services/      Ollama, Qdrant, embeddings, sessions, corpus
    config.py      configuration par variables d'environnement
    main.py        application FastAPI
  tests/           tests unitaires et intégration en mémoire
  Dockerfile
frontend/
  src/
    components/    sidebar, accueil, chat, Markdown, citations, diagnostics
    hooks/         session, historique local, streaming simulé, Échap
    services/      client HTTP
    test/          tests Vitest
  Dockerfile
nginx/nginx.conf   point d'entrée, proxy /api et en-têtes de sécurité
scripts/           diagnostic, initialisation Qdrant, ingestion
docker-compose.yml
docker-compose.gpu.yml
docker-compose.native-ollama.yml
Makefile
```

## Dépannage

**« unauthorized: authentication required » pendant le pull Docker**

Docker Hub peut limiter ou refuser un téléchargement de couche volumineuse.
Réessayez, vérifiez votre connexion, ou connectez-vous avec
`docker login`. En attendant, l'override `docker-compose.native-ollama.yml`
permet d'utiliser un Ollama déjà installé.

**Le healthcheck indique `model_missing`**

Le serveur Ollama répond mais le modèle configuré n'est pas téléchargé :

```bash
docker compose exec ollama ollama list
docker compose exec ollama ollama pull qwen2.5:3b
# puis alignez OLLAMA_MODEL dans .env et redémarrez le backend
docker compose up -d backend
```

**Qdrant indisponible / corpus vide**

```bash
docker compose ps qdrant
docker compose logs qdrant
docker compose exec backend python scripts/check_environment.py
docker compose exec backend python scripts/ingest_corpus.py
docker compose exec backend python scripts/ingest_corpus.py --corpus-dir /app/app/data/reference_corpus --force
```

Les PDF de `docs/references/` ne sont pas copiés dans l'image Docker : le
JSONL de référence généré est ingéré automatiquement au démarrage
(`QDRANT_AUTO_INGEST=true`). Pour le régénérer après modification des PDF,
lancer `scripts/ingest_reference_pdfs.py --no-index` en local puis reconstruire
l'image backend.

**Une session renvoie 410**

La session a expiré (TTL) ou a été supprimée. L'interface ouvre
automatiquement une nouvelle session et rejoue le message.

**Le port 8080 est déjà utilisé**

Modifiez `APP_PORT` dans `.env`, puis `docker compose up -d nginx`.

## Statut

Sprint 1 — prototype fonctionnel, non validé médicalement. Branches :
`main` (stable) et `dev` (développement).
