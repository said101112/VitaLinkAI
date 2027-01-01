# S2-02 — RAG multilingue et intégration Docker

> Historique du Sprint 2 (corpus 1.0). Pour exécuter la version finale 2.0, consulter [final-demo.md](final-demo.md). Les mesures S2-02 restent archivées et ne constituent pas de nouvelles mesures sur la version finale.

Responsable : Riyad Moukhliss. Ce lot est indépendant des branches voix et
multi-tour. Les trois fichiers manquants de `backend/app/models/` sont repris
à l'identique depuis `feature/s2-01-backend-multiturn` pour débloquer les imports ;
la règle Git `models/` devient `/models/` sans supprimer les autres exclusions.
Le code du workflow multi-tour et celui de la voix ne sont pas modifiés.

## 1. Déploiement reproductible (Windows / PowerShell)

Depuis la racine du dépôt, avec Docker Desktop actif (mode conteneurs Linux)
et le pilote NVIDIA fonctionnel :

```powershell
if (!(Test-Path .env)) { Copy-Item .env.example .env }
nvidia-smi
docker compose -f docker-compose.yml -f docker-compose.gpu.yml -f docker-compose.rag.yml config
docker compose -f docker-compose.yml -f docker-compose.gpu.yml -f docker-compose.rag.yml pull qdrant ollama nginx
docker compose -f docker-compose.yml -f docker-compose.gpu.yml -f docker-compose.rag.yml up --build -d
docker compose exec ollama ollama pull qwen2.5:3b
docker compose exec ollama ollama list
docker compose ps
Invoke-RestMethod http://localhost:8080/api/health
```

Sans GPU, omettre `-f docker-compose.gpu.yml`. L'override RAG installe les
dépendances de Sentence Transformers, sélectionne `BAAI/bge-m3`, utilise
Qwen 2.5 3B (adapté à une RTX 4060 8 Go), et crée une **collection dédiée**
`emergency_demo_corpus_s2_bge_m3`. Les embeddings restent sur CPU pour
réserver la VRAM au LLM. Les services initiaux et leurs valeurs par défaut
ne sont pas modifiés. Un premier démarrage peut prendre plusieurs minutes
(téléchargements Ollama, dépendances Python, poids BGE-M3).

Le téléchargement des images peut être relancé après une erreur TLS ; ne
pas désactiver la validation des certificats. En cas de difficulté persistante,
le projet dispose de l'override Ollama natif décrit dans le README.

Si le modèle Ollama vient d'être téléchargé, vérifier que le backend voit
`ollama: available`, puis exécuter la vérification réelle :

```powershell
docker compose exec backend python scripts/check_rag_stack.py --output /tmp/rag_stack.json
docker compose cp backend:/tmp/rag_stack.json docs/rag_stack_result.json
docker compose exec ollama ollama ps
```

`ollama ps` après une requête permet de vérifier si le modèle est chargé
en GPU/CPU ; la disponibilité du GPU seule ne prouve pas l'accélération.
Pour les 36 cas, ajouter `--all-cases`. Le script refuse de considérer un
repli heuristique comme un succès. Si le dossier `docs` est absent de
l'environnement conteneur, la commande `docker compose cp` le copie sur
l'hôte. Les sorties contiennent uniquement des exemples fictifs.

## 2. Comparaison hash vs BGE-M3

### Méthode

Le corpus de base contient 18 documents (6 scénarios × 3 langues), soit un
document par combinaison. Un score Hit@3 sur ce seul corpus ne renseignerait
pas le classement. Le jeu d'évaluation ajoute deux passages fictifs et
deux requêtes paraphrasées par combinaison scénario/langue : **54 documents
éligibles et 36 requêtes**. Les entrées FR, AR et darija latine sont
équilibrées (12 requêtes chacune). Ces 36 passages sont exclusivement chargés
dans les collections de benchmark ; ils ne sont pas ajoutés au corpus de
réponses de l'application.

La catégorie et la langue attendues sont fournies directement à la recherche
pour isoler les embeddings de la classification Ollama. La même collection
logique et les mêmes requêtes sont utilisées pour les deux encodeurs.
Les mesures incluent :

- Top-1 : part des documents attendus retrouvés en première position ;
- Recall@3 : part des documents attendus retrouvés parmi les trois premiers ;
- MRR@3 : moyenne de l'inverse du rang du document attendu (0 en cas d'absence) ;
- médiane de latence par requête (encodage et recherche), hors chargement ;
- temps de préparation du modèle et d'indexation séparés.

Avec trois documents éligibles par combinaison, Recall@3 est un contrôle de
couverture ; Top-1 et MRR sont plus discriminants. Le score de similarité
n'est pas une probabilité médicale. L'évaluation est petite, fictive et
n'est ni un benchmark clinique ni une mesure de généralisation.

Après les mesures de classement, cinq leurres à similarité maximale testent
les quatre filtres déterministes (statut, version, scénario et langue) ainsi
que deux cas sans document valide. Un seul document interdit ou une réponse
au test « version absente » fait échouer la vérification.

### Lancer le benchmark

L'override RAG installe les deux fournisseurs dans le conteneur :

```powershell
docker compose exec backend python scripts/benchmark_rag.py --provider both --output /tmp/rag_benchmark.json
docker compose cp backend:/tmp/rag_benchmark.json docs/rag_benchmark_result.json
```

Par défaut, les collections Qdrant sont créées en mémoire. Pour évaluer le
serveur Qdrant Docker, ajouter `--live-qdrant`. Les deux collections portent
un nom unique `vitallink_s2_02_...` et sont conservées pour inspection ; le
corpus applicatif n'est jamais écrasé. Les leurres seront présents dans ces
collections de test mais jamais dans celle de l'application.

Une comparaison est valide uniquement si les deux fournisseurs terminent sans
erreur. Une erreur (modèle non téléchargé, dépendance absente, garde-fou en
échec) est affichée et provoque un code retour non nul ; aucun résultat BGE-M3
n'est simulé.

### Résultat mesuré dans l'environnement de préparation

| Fournisseur | Requêtes | Top-1 | Recall@3 | MRR@3 | Violations |
|---|---:|---:|---:|---:|---:|
| Hash (Qdrant en mémoire) | 36 | 58,33 % | 100 % | 0,7824 | 0 |
| BGE-M3 | — | — | — | — | — |

La baseline hash a été réellement exécutée (1024 dimensions, Qdrant en
mémoire, médiane indicative 1,32 ms). Jeu de résultats détaillé et conditions : `rag_hash_baseline.json`. Les cinq leurres sont exclus du résultat de contrôle ; aucun résultat
n'est renvoyé pour la version absente ni la version contenant uniquement un
brouillon. Les valeurs BGE-M3, Docker et les performances GPU restent à
mesurer sur la machine cible. Ne pas déduire de gain sémantique à partir des
résultats non mesurés.

## 3. Tests et critères de livraison

```powershell
$env:PYTHONPATH="backend"
python -m pytest backend/tests -q
```

Tests S2-02 : validation du jeu équilibré, vrais résultats hash/Qdrant,
métriques incluant les absences, détection d'un Ollama dégradé et refus
d'assimiler les replis à une inférence réelle. Pour les tests locaux hors
Docker : installer `backend/requirements.txt`, puis
`backend/requirements-embeddings.txt` pour BGE-M3.

Avant clôture du ticket : joindre le JSON comparatif complet (hash + BGE-M3),
la sortie de `docker compose ps`, le résultat de santé, le rapport de
vérification et la confirmation du processeur utilisé par Ollama. Les tests
et résultats ne constituent aucune validation clinique.
