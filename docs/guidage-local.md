# Guidage séquentiel et déploiement isolé

Cette branche sert à une démonstration pédagogique sur des cas fictifs. Le canal est une application web installable avec micro et synthèse vocale. Le public visé est le témoin non formé au Maroc. Le corpus couvre le français, l’arabe standard, la darija et l’anglais. L’interface reste principalement en français.

## Lancer une instance séparée

Prévoir Docker Desktop avec Compose prenant en charge `!override`, PowerShell, Python avec `cryptography` et `httpx`, et de l’espace pour les modèles et images. Depuis la racine du dépôt, exécuter

```powershell
.\scripts\provision-secure.ps1
```

Avec un GPU NVIDIA configuré pour Docker, ajouter `-Gpu` pour Ollama. Le script utilise le projet `vitalink-secure`. Il prépare les images, puis deux conteneurs temporaires téléchargent BGE-M3, Whisper base et Qwen 2.5 7B. Ils ne reçoivent aucune conversation. Les téléchargements peuvent durer plusieurs heures selon le réseau. En cas d’interruption, relancer le script. Les volumes de modèles et les identifiants existants sont réutilisés.

Ouvrir [l’application locale](https://localhost:8443). L’écran VitaLinkAI de connexion remplace la fenêtre HTTP Basic. L’identifiant est `demo` et la clé d’accès se trouve dans `.local-secure/api-key.txt`. La session navigateur expire après huit heures, utilise un cookie HttpOnly/Secure/SameSite et peut être révoquée via Déconnexion. Pour un client API, utiliser l’en-tête `X-API-Key`. Ne jamais mettre la clé dans une capture, une URL ou le JavaScript. Le certificat autosigné de 90 jours sert au développement. L’installation de la PWA et les permissions du navigateur peuvent nécessiter un certificat approuvé. Ne pas désactiver la vérification TLS du navigateur.

Le déploiement HTTP de développement sur 8080 est distinct. Le fichier de surcharge `native-ollama` ne fait pas partie du profil isolé.

## Vérifier la démo

```powershell
docker compose -p vitalink-secure -f docker-compose.yml -f docker-compose.secure.yml ps
python scripts/check_secure.py
```

Le second contrôle utilise le certificat local et une session fictive. Il vérifie la connexion par formulaire, la déconnexion et une réponse 401 sans clé, vérifie la présence de Qwen et de la collection hybride, puis teste un message, une confirmation, la synthèse et la transcription de la question, et le repli en cas de réponse négative. Il supprime ensuite la session. Une transcription non vide ne mesure pas la qualité de la reconnaissance vocale. Vérifier aussi le micro sur le navigateur cible, notamment en darija. Les anciens fichiers de benchmark ne mesurent pas cette branche.

## Fonctionnement du guidage

1. Le bandeau d’urgence apparaît dès l’ouverture. Pour les références, voir le [Bulletin officiel marocain](https://documentationjuridiquemarocaine.gov.ma/fr/bo-en-ligne/view/37264#page=159), les [contacts du FCDO](https://www.gov.uk/foreign-travel-advice/morocco/getting-help) et le [répertoire des urgences au Maroc](https://infopratique.ma/vie-quotidienne/numeros-utiles/numeros-urgence-maroc/). Aucun appel n’est automatique. Ne pas composer de numéro pendant les essais.
2. Le navigateur demande la position à la création de la session. Le témoin peut refuser, corriger la valeur ou saisir un repère dans le bilan. La position reste dans le navigateur et figure dans la copie locale. Un fournisseur de géolocalisation du système peut utiliser le réseau selon les réglages du terminal.
3. Le LLM classe le message et extrait des faits. LangGraph applique les contrôles de confiance et les filtres. Qdrant combine deux classements par fusion réciproque des rangs, l’un dense avec BGE-M3, l’autre lexical avec des vecteurs creux. Chaque recherche est filtrée par scénario, langue, version et statut. Avec une fiche par couple scénario-langue, ce corpus ne permet pas de démontrer un gain de classement.
4. Le serveur compare la fiche au corpus local et vérifie que chaque extrait de `backend/app/data/steps.json` y figure à l’identique. Une divergence bloque le guidage. La fiche ne peut pas être remplacée par une réponse du modèle.
5. Une étape s’affiche intégralement. **Fait** avance, **Répéter** conserve l’étape et **Impossible** suspend le guidage. Pour les brûlures, l’étouffement et les saignements externes, une question fixe précède un geste conditionnel. Seule une réponse affirmative explicite à cette question le débloque. Une réponse négative ou incertaine parmi les choix proposés renvoie au régulateur. Une nouvelle situation peut changer la fiche sélectionnée.
6. Le bilan collecte les observations explicites. Les champs inconnus restent inconnus. La lecture vocale accepte seulement les messages fixes et les extraits autorisés. Le service worker ne conserve aucune donnée médicale et indique l’indisponibilité du guidage hors ligne.

## Limites à présenter

Les 40 fiches sont des adaptations pédagogiques de [ressources de la Croix-Rouge britannique](https://www.redcross.org.uk/first-aid/learn-first-aid). Le statut `APPROVED_DEMO` ne prouve aucune validation médicale. Les conditions indissociables d’un geste restent dans le même extrait. Il manque notamment des protocoles cliniques complets et relus pour la réanimation et la PLS. Avant tout usage réel, faire contrôler chaque texte, traduction, condition, ordre de priorité et chemin de repli par des professionnels habilités.

Les réseaux des services internes sont isolés dans le profil sécurisé. Nginx expose uniquement le port local 8443, limite le débit et vérifie la clé partagée. Presidio masque les courriels, certains numéros marocains et les coordonnées décimales dans le texte avant classification et dans les observations du modèle. Cela ne couvre pas tous les identifiants ni la voix brute. L’historique du build de production reste en mémoire. Ce dispositif ne constitue ni une certification de confidentialité ni un contrôle individuel des accès.
