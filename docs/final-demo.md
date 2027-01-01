> Guide historique. Pour la version séquentielle, consulter [le guide actuel](guidage-local.md).

# VitaLinkAI — livraison de démonstration finale

**Prototype académique non destiné à un usage réel.** Les fiches sont des adaptations pédagogiques rédigées par l'équipe à partir de ressources publiques. Elles ne constituent ni des protocoles cliniques homologués, ni des traductions officielles, ni un outil de diagnostic ou une garantie de sécurité médicale.

## 1. Lancement sur Windows (Docker Desktop)

Depuis la racine du dépôt et après avoir vérifié que Docker Desktop fonctionne :

```powershell
if (!(Test-Path .env)) { Copy-Item .env.example .env }
$env:RAG_QDRANT_COLLECTION = "emergency_demo_corpus_final_bge_m3"
$env:RAG_OLLAMA_MODEL = "qwen2.5:7b"
$compose = @("-f", "docker-compose.yml", "-f", "docker-compose.gpu.yml", "-f", "docker-compose.rag.yml")
docker compose @compose up --build -d
docker compose @compose exec ollama ollama list
docker compose @compose exec ollama ollama run qwen2.5:7b "Reply only with OK."
docker compose @compose exec -e PYTHONPATH=/app backend python scripts/ingest_corpus.py
docker compose @compose ps
Invoke-RestMethod http://localhost:8080/api/health
(Invoke-RestMethod http://localhost:8080/api/retrieval/documents).count
```

Le total attendu est **40**. Si le modèle Qwen n'est pas présent, faire `docker compose @compose exec ollama ollama pull qwen2.5:7b` avant le préchauffage. Les modèles téléchargés précédemment sont réutilisés via les volumes Docker. Ne pas exécuter `docker compose down -v` : cela effacerait les poids et index locaux. Sans GPU NVIDIA, retirer les deux arguments de la surcharge GPU.

Collection dédiée : `emergency_demo_corpus_final_bge_m3`, version documentaire 2.0. Les 30 fiches existantes sont conservées à l'identique ; les dix nouvelles fiches anglaises (DEMO-031 à DEMO-040) sont ajoutées sans réindexer les anciennes. L'ancienne collection Sprint 2 reste intacte. Si l'ancien cache Hugging Face est inaccessible, corriger uniquement son dossier dans le conteneur :

```powershell
docker compose @compose exec -u root backend sh -c "mkdir -p /home/appuser/.cache/huggingface/hub && chown -R appuser:appuser /home/appuser/.cache/huggingface"
docker compose @compose exec -e PYTHONPATH=/app backend python scripts/ingest_corpus.py
```

Interface : http://localhost:8080 ; API interactive : http://localhost:8080/api/docs.

## 2. Couverture du corpus (v2.0)

10 scénarios, 4 langues (français, arabe standard, darija latine et anglais), 40 fiches :
- arrêt cardiaque (absence de réponse et de respiration normale) ;
- étouffement ;
- hémorragie externe ;
- brûlure ;
- perte de conscience ;
- signes rapportés d'AVC ;
- convulsions ;
- traumatisme osseux suspecté ;
- ingestion toxique suspectée ;
- douleur thoracique.

Les fiches sont courtes, comportent une orientation générale et une question de bilan. Le champ `source` contient l'URL de la page pédagogique d'origine. Les identifiants historiques des six scénarios restent identiques mais la version et la collection changent. `approved_at=null` : aucun visa médical n'est revendiqué.

## 3. Architecture et comportement

React → Nginx → FastAPI → LangGraph (ou séquence de secours équivalente). Ollama reçoit le texte et renvoie uniquement une classification JSON interne. Pydantic valide le schéma ; le workflow détermine la décision et applique les filtres Qdrant (catégorie, langue, version, statut). La réponse textuelle reproduit la fiche stockée sans reformulation du LLM. Les tours suivants collectent des faits pour le bilan à partir de questions fixes. En cas de doute, de panne ou d'injection suspectée, réponse fixe de clarification ou repli ; aucun texte clinique généré.

La classification bénéficie d'indices lexicaux multilingues (français, arabe, darija latine, anglais), notamment pour les mots arabizi. Ces indices sont des candidats non diagnostiques transmis au LLM : ils n'attribuent pas une catégorie à sa place. En cas de désaccord explicite avec un indice unique, une seconde classification est demandée ; un désaccord persistant provoque une clarification sans récupération. Le premier test live du corpus v2.0 (1er janvier 2027, Qwen2.5:3B) a obtenu 19/30 cas (FR 8/10, AR 8/10, DARIJA 3/10) avant cette adaptation. Après adaptation, le 3B a obtenu 17/30 sans mauvais choix de fiche. Sur la même matrice, Qwen2.5:7B a obtenu 24/30 (FR 8/10, AR 8/10, DARIJA 8/10) et 30/30 catégories correctes ; six cas ont demandé une clarification. Ces résultats sont consignés dans `docs/final_model_comparison.json`. La matrice finale de 40 cas a été exécutée le 1er janvier 2027 à 16:25 UTC avec Qwen2.5:7B : **40/40 catégories correctes**, **32/40 parcours complets (80 %)**, 8 clarifications sans fiche erronée, latence médiane de **2 346 ms**. Par langue : FR 8/10, AR 7/10, DARIJA 8/10, EN 9/10. Les résultats détaillés sont conservés dans `docs/final_demo_check.json`. Il s'agit de résultats sur des exemples fictifs et non d'une validation clinique ni d'une mesure de généralisation.

Le module vocal utilise Whisper local, transcription à confirmer, puis TTS local restreint à une liste de contenus autorisés. L’anglais est accessible via le sélecteur (Whisper en, eSpeak en ou voix Piper locale si installée). L’interface reste en français. Les positions GPS sont demandées après consentement du témoin et restent dans le navigateur ; un repère manuel est proposé. Le bilan rassemble les observations rapportées, sans diagnostic ni envoi automatique.

Nginx expose l'interface uniquement sur 127.0.0.1 ; Ollama et Qdrant ne publient pas leurs ports. Le projet reste un prototype local HTTP, sans authentification, TLS ni validation de production.

## 4. Vérifications de livraison

- Tests backend : `PYTHONPATH=backend python -m pytest backend/tests -q` (PowerShell : `$env:PYTHONPATH="backend"; python -m pytest backend/tests -q`).
- Frontend : `cd frontend; npm ci; npm run build; npm test`.
- Test live : après provisionnement du corpus :
  ```powershell
  docker compose @compose exec backend python scripts/check_rag_stack.py
  docker compose @compose exec backend python scripts/check_rag_stack.py --all-cases --output /tmp/final_demo_check.json
  docker compose @compose cp backend:/tmp/final_demo_check.json docs/final_demo_check.json
  ```
  Le premier teste 4 exemples FR/AR/DARIJA/EN ; le second teste 40 messages fictifs. Ne pas présenter un résultat non observé. Un cas non reconnu est un échec d'évaluation mais déclenche un repli sûr.
- Test vocal : enregistrer un exemple fictif, confirmer la transcription, puis écouter la réponse. Le premier démarrage STT peut télécharger un modèle.
- Test GPS : utiliser le bouton d'autorisation (ou saisir un repère fictif) et copier le bilan.
- Test de sécurité : message sans scénario ou demande de contourner les règles → repli, sans fiche inventée.

Le benchmark historique v1.0 de 36 requêtes reste reproductible via `scripts/benchmark_rag.py` et son corpus gelé dans `scripts/fixtures/s2-02/`. Les résultats enregistrés 58,33 % → 83,33 % ne mesurent pas le corpus v2.0.

## 5. Sources documentaires

Ressources publiques consultées le 1er janvier 2027, résumées et adaptées pour l'exercice (pas de certification par les organismes). Tous les cas patient sont fictifs.

- British Red Cross : [arrêt respiratoire](https://www.redcross.org.uk/first-aid/learn-first-aid/unresponsive-and-not-breathing), [inconscience avec respiration](https://www.redcross.org.uk/first-aid/learn-first-aid/unresponsive-and-breathing), [étouffement](https://www.redcross.org.uk/first-aid/learn-first-aid/choking), [saignement](https://www.redcross.org.uk/first-aid/learn-first-aid/bleeding-heavily), [brûlures](https://www.redcross.org.uk/first-aid/learn-first-aid/burns), [AVC](https://www.redcross.org.uk/first-aid/learn-first-aid/stroke), [convulsions](https://www.redcross.org.uk/first-aid/learn-first-aid/seizures), [fractures](https://www.redcross.org.uk/first-aid/learn-first-aid/broken-bone), [intoxication](https://www.redcross.org.uk/first-aid/learn-first-aid/poisoning), [douleur thoracique](https://www.redcross.org.uk/first-aid/learn-first-aid/heart-attack).
- [NHS — First aid](https://www.nhs.uk/tests-and-treatments/first-aid/).
- Numéros Maroc : [UK FCDO](https://www.gov.uk/foreign-travel-advice/morocco/getting-help) et [US Department of State](https://travel.state.gov/en/international-travel/travel-advisories/morocco.html) indiquent 150 pour ambulance / pompiers, et le second confirme 15 depuis un fixe. Le [Bulletin officiel marocain de décembre 2023](https://documentationjuridiquemarocaine.gov.ma/fr/bo-en-ligne/view/37264#page=159) mentionne également le SAMU 141 et la protection civile 15. Le 112 n'est pas présenté comme un numéro médical universel, faute de confirmation suffisante de ce rôle. Le 112 figure dans le bandeau comme police depuis un mobile. Aucun appel automatique.

**Limites :** modèle local 7B, classification darija et voix non garanties ; corpus volontairement limité ; aucune validation clinique, analyse de données personnelles réelle, ni mise en production.
