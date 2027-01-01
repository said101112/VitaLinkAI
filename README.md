# VitaLinkAI — Assistant pré-hospitalier · démonstration finale

Prototype académique de chatbot agentique de premiers secours et
d'assistance pré-hospitalière. L'interface accepte des messages en
**français**, **arabe**, **darija** et **anglais**, puis affiche uniquement des documents
pédagogiques sourcés, autorisés uniquement pour la démonstration.

> **Avertissement** : ce projet est un prototype de recherche. Il ne pose
> aucun diagnostic, ne prescrit aucun traitement, ne contacte pas
> les secours et ne remplace jamais une évaluation par un professionnel de
> santé. Les fiches sont des paraphrases pédagogiques de sources publiques,
> non validées cliniquement. Ne pas utiliser pour une urgence réelle.

**Pour la démonstration finale, suivre en priorité le [guide de lancement](docs/final-demo.md).**

## Sommaire

- [Architecture](#architecture)
- [Démarrage rapide avec Docker](#démarrage-rapide-avec-docker)
- [Utiliser un Ollama natif](#utiliser-un-ollama-natif)
- [Développement local](#développement-local)
- [Tests](#tests)
- [API](#api)
- [Canal vocal (Sprint 2)](#canal-vocal-sprint-2)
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
                       └── Qdrant   : corpus de démonstration approuvé
```

- **Backend** : FastAPI, Pydantic v2, workflow déterministe
  (`S0_WELCOME → S1_INTERPRETATION → S2_VALIDATION → S3_SELECTION →
  S4_RESPONSE → S5_END`), LangGraph lorsque disponible, sinon repli
  séquentiel équivalent.
- **NLP** : Ollama reçoit le message dans une enveloppe non fiable et doit
  renvoyer un JSON strict (catégorie, langue, confiance, observations,
  incertitude). Le modèle ne rédige jamais la réponse finale.
- **RAG** : Qdrant applique des filtres stricts
  `scenario + language + version + status=APPROVED_DEMO`. Aucun document
  hors corpus ne peut être retourné.
- **Embeddings** : fournisseur `hash` déterministe par défaut (démarrage
  rapide, hors ligne) ou `sentence-transformers` avec `BAAI/bge-m3`
  (optionnel, image plus lourde).
- **Sessions** : stockage en mémoire, TTL configurable (410 après
  expiration), limite de messages par session. Le contexte multi-tour
  (observations explicites `KNOWN`, dernière catégorie connue, langue,
  clarification en attente) est transmis au tour suivant.
- **Frontend** : React 18 + TypeScript + Vite, bandeau d'urgence permanent,
  rendu structuré de la réponse, messages d'erreur non techniques.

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
et ingère automatiquement le corpus de démonstration.

Le modèle Ollama **n'est pas téléchargé automatiquement**. Après le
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
python scripts/check_environment.py
```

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

Résultat de référence Sprint 2 : **103 passed, 3 skipped** (les 3 tests
`integration` sont ignorés par défaut). Les tests utilisent un faux serveur
Ollama et un Qdrant en mémoire ; aucun service externe n'est requis.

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
npm test          # Vitest + Testing Library (16 tests)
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
| `GET` | `/api/voice/status` | Disponibilité des moteurs vocaux locaux |
| `POST` | `/api/voice/transcribe` | Audio → proposition de transcription (Whisper local) |
| `POST` | `/api/voice/synthesize` | Réponse fixe → audio WAV (TTS local, liste blanche) |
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
(`RETRIEVED_DEMO`, `CLARIFICATION`, `FALLBACK`), le document approuvé
éventuel, le motif de repli, le disclaimer et l'état de la session.

## Canal vocal (Sprint 2)

Prototype de canal vocal **100 % local** (S2-03) :

```text
micro → /voice/transcribe (Whisper local) → transcription PROPOSÉE
      → l'utilisateur confirme ou corrige → /sessions/{id}/messages (flux texte inchangé)
      → réponse fixe → bouton « Écouter » → /voice/synthesize (TTS local) → audio
```

- La transcription n'est **jamais envoyée automatiquement** : elle doit être
  confirmée ou corrigée, puis elle suit exactement le même pipeline (NLP,
  règles de sécurité) qu'un message écrit.
- La synthèse vocale n'accepte **que** les messages fixes et le contenu exact
  des documents `APPROVED_DEMO` : tout autre texte est refusé (`403`).
- Aucun audio ni transcription n'est stocké ou journalisé.
- Refus du micro, navigateur incompatible ou moteur indisponible : repli
  automatique sur le champ texte.

Moteurs : `faster-whisper` (modèle `base` par défaut, CPU int8) et
`espeak-ng` (défaut Docker) ou Piper (`make download-voices`, puis
`VOICE_TTS_PROVIDER=piper`). Mesures de latence, choix du modèle et limites :
[docs/voice.md](docs/voice.md).

## Corpus de démonstration

`backend/app/data/demo_corpus/demo_corpus.jsonl` contient **40 fiches pédagogiques sourcées** (`DEMO-001` à `DEMO-040`) : 10 scénarios × 4 langues (FR, AR, DARIJA, EN), version 2.0. Le statut `APPROVED_DEMO` signifie uniquement autorisé dans le prototype, jamais validé médicalement. Les sources sont dans les métadonnées des fiches.

- Aucun protocole n’est présenté comme validé cliniquement.
- Ingestion et validation : `python scripts/ingest_corpus.py`.
- Réindexation complète : `python scripts/ingest_corpus.py --recreate`.
- Les documents sont filtrés par scénario, langue, version et statut ; le
  score de similarité est indicatif et n'a aucune valeur médicale.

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
| `OLLAMA_MODEL` | `qwen2.5:14b` | Modèle de classification |
| `OLLAMA_ALT_MODEL` | `qwen2.5:3b` | Modèle léger de secours |
| `OLLAMA_TIMEOUT_SECONDS` | `30` | Délai maximal d'inférence |
| `QDRANT_COLLECTION` | `emergency_demo_corpus_final_hash` | Collection Qdrant |
| `QDRANT_AUTO_INIT` / `QDRANT_AUTO_INGEST` | `true` | Initialisation au démarrage |
| `EMBEDDING_PROVIDER` | `hash` | `hash` ou `sentence-transformers` |
| `CONFIDENCE_THRESHOLD` | `0.60` | Seuil minimal de classification |
| `MAX_MESSAGE_LENGTH` | `2000` | Longueur maximale d'un message |
| `SESSION_TTL_SECONDS` | `3600` | Durée de vie d'une session |
| `SESSION_MAX_MESSAGES` | `100` | Nombre maximal de messages |
| `VITE_EMERGENCY_CONTACT_PLACEHOLDER` | Maroc, 150 / 15 fixe | Numéro affiché, configurable |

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

- Le modèle local **n'écrit pas** la réponse utilisateur : il ne produit
  qu'un objet de classification validé par Pydantic.
- Le prompt système interdit explicitement le diagnostic, la prescription,
  les posologies et les instructions médicales inventées.
- Le contenu utilisateur est encodé comme donnée non fiable ; les consignes
  hostiles détectées déclenchent un repli `PROMPT_INJECTION_SUSPECTED`.
- Seuls les documents `APPROVED_DEMO` de la bonne langue, du bon scénario et
  de la bonne version peuvent être affichés.
- Le bandeau est configurable ; les numéros 150 et 15 depuis un fixe sont documentés dans le guide final. Aucun appel automatique.
- L'API reste disponible même si Ollama ou Qdrant sont indisponibles.
- Aucun secret n'est versionné ; `.env` est ignoré par Git.

## Limites connues

- Sessions stockées **en mémoire** : elles ne survivent pas à un redémarrage
  et ne sont pas partagées entre plusieurs workers/instances.
- Corpus de 10 scénarios pédagogiques ; aucune validation clinique ni garantie de complétude.
- Les embeddings `hash` sont lexicaux, non sémantiques ; activez
  `sentence-transformers` pour une meilleure recherche.
- La qualité de classification dépend du modèle Ollama choisi et de la
  langue (la darija reste la plus difficile).
- Pas d'authentification, pas de TLS, pas de chiffrement au repos : ce
  prototype doit rester sur un réseau local de démonstration.
- Aucune validation clinique n'a été réalisée.

## Structure du dépôt

```text
backend/
  app/
    agents/        workflow déterministe (LangGraph + repli)
    api/           routes FastAPI et dépendances
    core/          messages, exceptions, sécurité, logs
    data/          corpus pédagogique de démonstration
    models/        schémas Pydantic et énumérations
    services/      Ollama, Qdrant, embeddings, sessions, corpus
    config.py      configuration par variables d'environnement
    main.py        application FastAPI
  tests/           tests unitaires et intégration en mémoire
  Dockerfile
frontend/
  src/
    components/    bandeau d'urgence, chat, saisie, statut
    hooks/         session et santé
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
```

**Une session renvoie 410**

La session a expiré (TTL) ou a été supprimée. L'interface ouvre
automatiquement une nouvelle session et rejoue le message.

**Le port 8080 est déjà utilisé**

Modifiez `APP_PORT` dans `.env`, puis `docker compose up -d nginx`.

## Statut

Sprint 1 — prototype fonctionnel, non validé médicalement. Branches :
`main` (stable) et `dev` (développement).
