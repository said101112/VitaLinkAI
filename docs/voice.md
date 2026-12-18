# S2-03 — Canal vocal local : reconnaissance et synthèse

> Prototype académique. Le canal vocal ne change rien aux règles de sécurité :
> il produit du **texte confirmé par l'utilisateur**, qui suit ensuite le même
> pipeline qu'un message écrit, et il ne **lit à voix haute que des textes
> fixes** déjà affichables.

## Objectif et critères d'acceptation

| Critère | Statut | Où |
| --- | --- | --- |
| Évaluer et intégrer un Whisper local adapté aux ressources | ✅ `tiny` / `base` / `small` mesurés, `base` retenu | [Mesures](#mesures) |
| Transcription → flux de messages, avec confirmation ou correction | ✅ panneau de vérification éditable, aucun envoi automatique | `frontend/src/components/VoiceInput.tsx` |
| Synthèse vocale locale des réponses fixes du corpus | ✅ Piper ou espeak-ng, liste blanche stricte | `backend/app/services/tts_service.py` |
| Refus du micro, repli texte, exemples FR / AR / darija fictifs | ✅ tests backend + frontend | `backend/tests/test_voice.py`, `frontend/src/test/VoiceInput.test.tsx` |
| Démonstration voix → texte → réponse → audio | ✅ `make bench-voice-e2e` | [Chaîne complète](#chaîne-complète-voix--texte--réponse--audio) |
| Latence et limites documentées | ✅ ce document + `docs/voice_benchmark.json` | — |

## Architecture

```text
Navigateur (MediaRecorder, webm/opus)
  │  1. POST /api/voice/transcribe   (audio en mémoire, ≤ 4 Mo, ≤ 60 s)
  ▼
faster-whisper (CTranslate2, CPU int8, VAD)  ──►  transcription PROPOSÉE
  │                                                + langue suggérée
  │                                                + indicateur « incertain »
  ▼
Panneau « Vérifiez la transcription » : l'utilisateur confirme, corrige,
réenregistre ou annule. Rien n'est envoyé sans clic explicite.
  │  2. POST /api/sessions/{id}/messages   (flux texte INCHANGÉ : NLP, règles,
  ▼                                          filtres Qdrant, réponses fixes)
Réponse fixe (RETRIEVED_DEMO / CLARIFICATION / FALLBACK)
  │  3. bouton « Écouter » → POST /api/voice/synthesize
  ▼
Liste blanche : messages fixes de app/core/messages.py
                + contenu exact des documents APPROVED_DEMO  ──► sinon 403
  │
  ▼
Piper (voix neuronales .onnx) ou espeak-ng  ──►  audio/wav (Cache-Control: no-store)
```

### Endpoints

| Méthode | Route | Rôle |
| --- | --- | --- |
| `GET` | `/voice/status` | Disponibilité STT / TTS (l'interface masque ce qui est indisponible) |
| `POST` | `/voice/transcribe` | `multipart/form-data` : `audio` + `language` (optionnel, `FR`/`AR`/`DARIJA`). Renvoie `text`, `suggested_language`, `low_confidence`, `requires_confirmation: true`, latences |
| `POST` | `/voice/synthesize` | `{"text", "language"}` → `audio/wav`. En-têtes `X-TTS-Latency-Ms`, `X-TTS-Audio-Seconds`, `X-TTS-Voice` |

Codes d'erreur : `413 AUDIO_TOO_LARGE`, `422 AUDIO_INVALID`,
`403 SPEECH_TEXT_NOT_ALLOWED`, `503 VOICE_UNAVAILABLE`. Toutes ces erreurs
laissent le champ texte pleinement utilisable.

### Garanties de sécurité

1. **Pas d'injection directe** : `/voice/transcribe` ne touche jamais à la
   session (testé : `test_transcription_does_not_send_a_chat_message`).
2. **Confirmation humaine obligatoire** : `requires_confirmation` est toujours
   `true` ; l'interface n'a pas de chemin d'envoi automatique.
3. **La voix ne peut pas « dire » plus que l'écran** : la synthèse refuse tout
   texte hors liste blanche, y compris un document approuvé modifié d'un seul
   mot (testé : `test_synthesize_rejects_tampered_document`).
4. **Confidentialité** : audio lu en mémoire (lecture bornée à 4 Mo + 1 octet),
   jamais écrit sur disque ; seules des métriques (durée, latence, langue)
   sont journalisées, jamais la transcription.
5. **Tout est local** : les modèles sont téléchargés une fois puis exécutés
   hors ligne ; aucun service cloud de reconnaissance ou de synthèse.

## Choix du modèle Whisper

`faster-whisper` (réimplémentation CTranslate2 de Whisper) plutôt que
`openai-whisper` : environ 4 fois plus rapide sur CPU en int8, sans PyTorch
(image Docker bien plus légère), avec décodage webm/ogg intégré (PyAV) et un
filtre VAD qui ignore les silences.

**Modèle par défaut : `base`.** Sur la machine de test (CPU portable, sans
GPU), c'est le meilleur compromis :

- `tiny` est 2 fois plus rapide mais fait environ 2 fois plus d'erreurs,
  surtout en arabe (CER 28 %) ;
- `small` est quasi parfait en français, mais environ 3 fois plus lent
  (≈ 4 s pour 3 à 4 s d'audio, RTF ≈ 1) : l'attente devient perceptible ;
- `base` transcrit une phrase de 3 à 4 s en ≈ 1,3 s (RTF ≈ 0,37).

Sur une machine plus puissante ou avec GPU (`WHISPER_DEVICE=cuda`,
`WHISPER_COMPUTE_TYPE=float16`), `small` voire `medium` sont recommandés pour
l'arabe et la darija. Changer de modèle se fait avec la seule variable
`WHISPER_MODEL`.

## Mesures

Machine : Intel Core i5-10210U (4 cœurs / 8 threads, 1,6 GHz), 16 Go RAM,
Windows 11, CPU uniquement, int8, `beam_size=1`, médiane de 3 passages.
Données brutes : [`voice_benchmark.json`](voice_benchmark.json).
Reproduire : `make bench-voice` (ou la commande dans
[Reproduire](#reproduire)).

> ⚠️ **Audio synthétique.** Faute d'enregistrements réels, l'audio de test
> est généré par Piper à partir des phrases fictives de
> `backend/app/data/voice_samples/samples.json`. Une voix de synthèse est plus
> propre qu'un micro réel (pas de bruit, diction régulière) : **les taux
> d'erreur ci-dessous sont optimistes**. Les latences, elles, sont
> représentatives. Pour des chiffres réalistes, enregistrez des phrases
> fictives sous `recordings/<id>.webm` et lancez le script avec
> `--audio-dir recordings`.

### Reconnaissance (STT)

Phrases de 3 à 5 s. CER = taux d'erreur caractère après normalisation
(casse, ponctuation, diacritiques arabes).

| Modèle | Chargement (cache) | Latence médiane FR | AR | Darija | RTF moyen | CER moyen FR | AR | Darija |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `tiny` | 2,6 s | 723 ms | 759 ms | 708 ms | 0,20 | 14,9 % | 28,1 % | 16,9 % |
| **`base`** | **1,0 s** | **1 301 ms** | **1 231 ms** | **1 423 ms** | **0,37** | **7,2 %** | **11,1 %** | **11,6 %** |
| `small` | 2,4 s | 3 820 ms | 3 980 ms | 3 879 ms | 1,04 | 0,0 % | 8,2 % | 10,9 % |

Premier téléchargement des modèles (une seule fois, mis en cache dans le
volume `embedding_cache`) : `tiny` ≈ 75 Mo, `base` ≈ 145 Mo, `small`
≈ 480 Mo. Le modèle est chargé à la première transcription : la première
requête est donc plus lente (≈ +1 s pour `base`, observé 4,2 s au lieu de
1,3 s dans la chaîne complète).

Exemples de sorties `base` (référence → transcription) :

| Id | Référence | Transcription `base` |
| --- | --- | --- |
| fr-01 | Une personne saigne beaucoup au bras après une chute dans la cuisine. | Une personne s'aigne, beaucoup au bras après une chute dans la cuisine. |
| fr-03 | Un enfant s'étouffe avec un bonbon et ne peut plus parler. | Un enfant **sait tout** avec un bon bon et ne peut plus parler. |
| ar-01 | شخص ينزف بشدة من ذراعه بعد السقوط. | شخص ينزف بشدة من ذراعه بعد السقوط. |
| ar-02 | طفل يختنق ولا يستطيع التنفس. | تفلون يختني غولا يستطيع التنفسة. |
| darija-01 | واحد الراجل كيسيل ليه الدم بزاف من يدو. | واحد الراجل كي سيليه الدم بزاف من يدو. |

L'exemple `fr-03` est instructif : « s'étouffe » devient « sait tout », et le
mot-clé de la catégorie CHOKING disparaît. C'est exactement pourquoi la
transcription n'est qu'une **proposition** à vérifier, et pourquoi
l'interface signale les transcriptions incertaines (`avg_logprob < -0,8`).

### Synthèse (TTS) — Piper `medium`

Latence = temps pour produire **tout** le fichier WAV avant le début de la
lecture (pas de streaming).

| Langue | Texte | Caractères | Latence médiane | 1er appel | Durée audio | RTF |
| --- | --- | --- | --- | --- | --- | --- |
| FR | clarification | 312 | 1 294 ms | 2 453 ms | 16,2 s | 0,08 |
| FR | document DEMO-001 (avec en-tête et pied) | 535 | 2 490 ms | 2 331 ms | 30,7 s | 0,08 |
| AR | clarification | 223 | 2 289 ms | 3 363 ms | 27,6 s | 0,08 |
| AR | document DEMO-002 | 379 | 4 261 ms | 4 133 ms | 46,2 s | 0,09 |
| DARIJA | clarification | 239 | 1 502 ms | 1 486 ms | 18,0 s | 0,08 |
| DARIJA | document DEMO-003 | 446 | 2 488 ms | 2 546 ms | 30,9 s | 0,08 |

Le premier appel par langue inclut le chargement de la voix (≈ 1 s).
espeak-ng (moteur par défaut dans Docker, synthèse par formants) est
généralement bien plus rapide que Piper mais beaucoup moins naturel. **Il
n'a pas été mesuré** : il n'est pas installé sur la machine de test (Windows).
Lancez `make bench-voice` dans le conteneur pour obtenir ses chiffres.

### Chaîne complète voix → texte → réponse → audio

`scripts/benchmark_voice.py --e2e-only --api-url …` : audio → `/voice/transcribe`
→ `/sessions/{id}/messages` (transcription acceptée telle quelle) →
`/voice/synthesize` sur la réponse obtenue.

| Id | STT (ms) | Chat (ms) | TTS (ms) | Total (ms) | Source de réponse |
| --- | --- | --- | --- | --- | --- |
| fr-01 | 4 224 (chargement du modèle) | 536 | 2 441 | 7 201 | FALLBACK |
| fr-02 | 1 287 | 534 | 1 237 | 3 058 | FALLBACK |
| fr-03 | 1 263 | 502 | 1 178 | 2 943 | FALLBACK |
| ar-01 | 1 303 | 528 | 2 912 | 4 743 | FALLBACK |
| ar-02 | 1 374 | 509 | 1 931 | 3 814 | FALLBACK |
| darija-01 | 1 368 | 501 | 1 028 | 2 897 | FALLBACK |
| darija-02 | 1 430 | 520 | 2 017 | 3 967 | FALLBACK |

**Conditions de cette mesure :** API lancée localement avec un Qdrant en
mémoire et **sans Ollama** (Docker indisponible sur la machine de test). Le
flux texte a donc renvoyé ses messages fixes de repli (`FALLBACK`), lus
ensuite par la synthèse vocale. La chaîne voix → texte → réponse → audio
fonctionne de bout en bout, mais le temps « Chat » n'inclut pas l'inférence du
LLM : avec `qwen2.5` sur CPU, comptez plusieurs secondes de plus. Le chemin
`RETRIEVED_DEMO` → audio est couvert par
`test_synthesize_rendered_demo_answer` (LLM simulé). Pour la démonstration
complète : `make up`, puis `make bench-voice-e2e`.

**Ordre de grandeur pour l'utilisateur** (`base` + Piper, CPU) : ≈ 1,3 s
entre la fin de la parole et l'affichage de la transcription, puis le temps
de relecture, puis ≈ 1,2 à 4 s avant le début de la lecture audio d'une
réponse.

## Tests

| Scénario | Test |
| --- | --- |
| Transcription = proposition, confirmation requise, indice de langue `fr` | `test_transcribe_returns_proposal_requiring_confirmation` |
| Exemples fictifs FR / AR / darija, langue suggérée (darija conservée) | `test_transcribe_language_hints` (paramétré), `VoiceInput › gère un exemple fictif en AR/DARIJA` |
| La transcription n'envoie rien dans la session | `test_transcription_does_not_send_a_chat_message` |
| Transcription incertaine ou vide signalée, envoi vide bloqué | `test_low_confidence_and_empty_transcripts_are_flagged`, `VoiceInput › signale…`, `› empêche l'envoi…` |
| Limites taille et durée, audio indécodable | `test_upload_size_limit`, `test_audio_duration_limit`, `test_empty_and_undecodable_audio` |
| STT désactivé ou dépendance absente → 503, le chat texte fonctionne | `test_stt_disabled_returns_503_and_chat_still_works`, `test_missing_whisper_dependency_degrades_gracefully` |
| **Refus de la permission micro → message + repli texte** | `VoiceInput › bascule vers le texte quand la permission micro est refusée` |
| Navigateur sans MediaRecorder, moteur indisponible | `VoiceInput › indique un navigateur…`, `› désactive le micro…`, `› affiche un repli texte…` |
| Correction manuelle avant envoi, micro libéré après l'enregistrement | `VoiceInput › propose la transcription sans l'envoyer…` |
| TTS : message fixe OK, réponse `RETRIEVED_DEMO` OK, texte libre et document modifié refusés | `test_synthesize_*` |
| TTS indisponible → erreur non bloquante | `test_synthesize_when_engine_unavailable`, `SpeakButton › affiche une erreur…` |

Les tests utilisent un Whisper et un moteur TTS simulés : ils tournent hors
ligne, sans les dépendances vocales.

## Configuration

| Variable | Défaut | Rôle |
| --- | --- | --- |
| `INSTALL_VOICE` | `true` | Installe faster-whisper, piper-tts et espeak-ng dans l'image |
| `VOICE_STT_ENABLED` | `true` | Active la reconnaissance |
| `WHISPER_MODEL` | `base` | `tiny`, `base`, `small`, `medium`… |
| `WHISPER_DEVICE` / `WHISPER_COMPUTE_TYPE` | `cpu` / `int8` | `cuda` / `float16` sur GPU |
| `WHISPER_BEAM_SIZE` | `1` | 5 = un peu plus précis, environ 2 fois plus lent |
| `VOICE_MAX_UPLOAD_BYTES` / `VOICE_MAX_AUDIO_SECONDS` | `4000000` / `60` | Limites d'enregistrement |
| `VOICE_TTS_PROVIDER` | `espeak` | `espeak`, `piper` ou `disabled` |
| `PIPER_VOICE_FR` / `PIPER_VOICE_AR` | `fr_FR-siwis-medium` / `ar_JO-kareem-medium` | Voix Piper dans `./voices` |

Activer Piper : `make download-voices` (environ 2 × 63 Mo dans `./voices`,
ignoré par git), puis `VOICE_TTS_PROVIDER=piper` dans `.env`. Le dossier est
monté en lecture seule dans le conteneur backend.

Nginx : `Permissions-Policy` autorise désormais `microphone=(self)` (le
Sprint 1 bloquait le micro), et `client_max_body_size` passe à 5 Mo.
`getUserMedia` exige un contexte sécurisé : `localhost` convient, mais un
déploiement sur le réseau doit passer en HTTPS.

## Limites connues

- **Darija** : Whisper n'a pas de code darija. La darija est transcrite avec
  le modèle arabe, en écriture arabe, avec des mots collés ou coupés
  (« ف يدو » → « فيدو ») et des confusions avec l'arabe standard. Les phrases
  mêlant darija et français sont fréquentes et mal gérées. La langue
  `DARIJA` choisie dans l'interface est conservée, mais rien n'est détecté
  acoustiquement.
- **Arabe** : erreurs nettement plus élevées qu'en français, même sur audio
  synthétique (« طفل يختنق » → « تفلون يختني »). `small` ou plus est
  recommandé dès qu'un GPU est disponible.
- **TTS darija** : les réponses darija du corpus sont écrites en lettres
  latines (arabizi, « 3afak », « l7ala »). Aucune voix locale ne sait les lire
  correctement : la voix française est utilisée par défaut, ce qui donne une
  prononciation approximative. Une darija en écriture arabe serait lue par la
  voix arabe.
- **TTS arabe** : la voix `ar_JO-kareem` est jordanienne, en arabe standard
  sans diacritiques, avec une prosodie parfois erronée.
- **Latence TTS** : tout le WAV est produit avant la lecture. Un document long
  attend jusqu'à environ 4 s. Piste : découper par phrase et diffuser en
  continu.
- **Pas de streaming STT** : la transcription commence après « Arrêter ». Pas
  de détection automatique de fin de parole côté navigateur.
- **Mesures** : audio synthétique (CER optimiste), une seule machine, 7
  phrases. À compléter avec de vrais enregistrements fictifs de plusieurs
  locuteurs et dans du bruit.
- **Charge** : un seul modèle Whisper partagé et un traitement par requête
  dans un thread. Plusieurs transcriptions simultanées se ralentissent
  mutuellement sur CPU.
- **Safari / iOS** : MediaRecorder produit du `audio/mp4`, accepté par PyAV
  mais non testé ici.

## Reproduire

```bash
# Dépendances locales (hors Docker)
pip install -r backend/requirements.txt -r backend/requirements-voice.txt
make download-voices                       # voix Piper FR + AR

# Mesures moteurs (STT + TTS), rapport JSON
python scripts/benchmark_voice.py --tts-provider piper --voices-dir voices \
  --whisper-models tiny,base,small --runs 3 --output docs/voice_benchmark.json

# Avec de vrais enregistrements fictifs : recordings/fr-01.webm, ar-01.webm…
python scripts/benchmark_voice.py --audio-dir recordings --whisper-models base

# Chaîne complète sur la pile Docker démarrée
make up && make bench-voice-e2e
```
