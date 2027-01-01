# Intégration finale de l'interface VitaLinkAI

## Périmètre

Interface verte et crème issue de la branche de Said Nichan
`feature/s2-01-backend-multiturn` (commit amont `a13c1230f46b7864f422af861d07ef41974f6e4e`).
Intégration sélective sur la version de démonstration testée de
`feature/s2-02-rag-bge-m3` : le backend, les modèles, le corpus, les scripts
d'évaluation et la configuration Docker demeurent inchangés.

- Navigation rétractable, historique local et possibilité de l'effacer.
- 10 scénarios de démonstration et 4 langues : les exemples sont ceux du
  fichier `scripts/final_demo_cases.json`.
- STT local avec confirmation et correction avant envoi ; TTS local sur les
  réponses autorisées par le serveur.
- Tiroir des sources (identifiant, version, langue, similarité, lien d'origine),
  détails de classification et diagnostics locaux, y compris le statut vocal.
- Tiroir « Bilan » : observations de session, champs inconnus, repère ou
  géolocalisation consentie, copie du bilan. La position ne rejoint pas
  l'historique persistant ; aucun envoi automatique.
- Une conversation sauvegardée ne reprend l'état serveur que si le résumé
  confirme la même session et le même nombre de tours. Sinon elle est en
  lecture seule. Une relance après échec utilise une nouvelle session.
- L'animation d'affichage ne constitue pas un streaming du modèle :
  « Afficher tout » révèle la réponse complète sans interrompre le serveur.

Le prototype est réservé aux scénarios fictifs ; l'historique conserve les
textes localement. Ne pas y saisir de données personnelles réelles. Effacer
l'historique supprime les copies du navigateur, pas les sessions serveur
temporaires. Aucune validation clinique ni utilisation opérationnelle.

## Vérification de l'intégration

- `npm run build` : succès (TypeScript et Vite).
- `npm test` : **49 tests passés**, dont un test d'intégration de l'application
  avec API simulée et des tests de restauration/expiration/relance de session.
- `PYTHONPATH=backend python -m pytest backend/tests -q` :
  **204 tests passés, 3 ignorés**.
- Les résultats du modèle réel enregistrés dans `final_demo_check.json` et
  `final_model_comparison.json` concernent le backend déjà testé, qui n'a pas
  été modifié. L'interface intégrée devra être vérifiée visuellement et avec
  le microphone, les haut-parleurs et la géolocalisation sur la machine de démo.

## Démonstration

Ouvrir http://localhost:8080. Choisir une langue, puis un scénario fictif.
Ouvrir le document cité, les détails d'analyse et le tiroir Bilan. Faire une
nouvelle conversation avant de changer de scénario. Tester le micro,
confirmer la transcription, écouter la réponse et copier le bilan.
