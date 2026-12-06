# Conseiller IA commerçant : application mobile style Max it (prototype)

Une personne qui veut lancer une activité dans une commune pilote (**Cocody, Marcory, Plateau**) discute avec **Akissi**, un conseiller IA. Akissi exécute le modèle prédictif et indique l'activité la plus adaptée, si le projet a de bonnes chances de marcher et pourquoi, ainsi que les jours forts et l'effet de fin de mois. La conversation se fait par écrit ou par **note vocale**, en **français**, en **bambara** (modèles exécutés en local sur le PC) ou en **baoulé**.

```
app_mobile/
├── backend/                 API Python (FastAPI) : agent IA, modèle prédictif, chaîne vocale
│   ├── main.py              routes /api/chat, /api/voix, /api/audio, /api/sante…
│   ├── prompts/system_prompt.md   ← rôle, manière de répondre, limites de Akissi (à modifier librement)
│   ├── agent/agent.py       boucle DeepSeek + appels d'outils (+ mode démo sans clé)
│   ├── agent/outils.py      outils exposés à l'IA = appels au modèle prédictif
│   ├── modele/interface.py  contrat du modèle prédictif
│   ├── modele/provisoire.py modèle PROVISOIRE (règles explicables, données Flux Vision simulées)
│   ├── modele/equipe.py     ← emplacement prévu pour VOTRE modèle
│   ├── voix/fournisseurs.py reconnaissance vocale, traduction, synthèse (fournisseurs interchangeables)
│   ├── .env.example         configuration (clé DeepSeek, voix…)
│   └── tests/               tests automatiques (pytest)
└── mobile/                  application Expo (React Native, SDK 58) : Accueil, Conseiller IA, Mes analyses, Réglages
```

## 1. Lancer le backend (sur le PC)

```bash
cd app_mobile/backend
copy .env.example .env        # puis renseigner DEEPSEEK_API_KEY
pip install -r requirements.txt
python preparer_donnees.py    # résume les données Flux Vision par commune (une fois)
python -m uvicorn main:app --host 0.0.0.0 --port 8000
```
Ou double-cliquer sur `lancer_backend.bat`. La documentation interactive de l'API est sur http://localhost:8000/docs.

**Sans clé DeepSeek**, le backend fonctionne en *mode démo* : il appelle les mêmes outils et rédige des réponses types. C'est pratique pour une démonstration hors ligne.

## 2. Lancer l'application (sur le téléphone)

```bash
cd app_mobile/mobile
npm install
npx expo start
```
Scanner le QR code avec **Expo Go** (Android ou iOS), le téléphone étant sur le **même Wi-Fi** que le PC. L'application cherche le serveur sur l'adresse du PC, port 8000. Sinon, saisir l'adresse dans *Réglages* (ex. `http://192.168.1.25:8000`, voir `ipconfig`) puis cliquer sur « Enregistrer et tester ». Cet écran indique aussi le mode d'IA, le modèle utilisé et l'état de chaque brique vocale.

Version web pour une démonstration sur écran : `npx expo start --web`. Les notes vocales fonctionnent mieux sur téléphone.

## 3. L'IA : DeepSeek, system prompt et agent

- **Modèle** : `DEEPSEEK_MODEL=deepseek-v4-flash` par défaut. Les noms `deepseek-chat` et `deepseek-reasoner` sont dépréciés depuis le 24/07/2026.
- **System prompt** : `backend/prompts/system_prompt.md`. Il définit le rôle de Akissi, son style (français simple, réponses courtes, verdict clair), le déroulé de la conversation (une question à la fois, appel du modèle dès que l'activité et la commune sont connues, alternatives si le verdict est mauvais), l'honnêteté obligatoire (aucune garantie, données simulées, concurrence non mesurée) et les interdits (pas de données personnelles, pas de conseil juridique ou bancaire précis, renvoi vers le CEPICI). En mode vocal, une consigne ajoutée automatiquement impose des réponses courtes, sans mise en forme.
- **Agent** : DeepSeek reçoit 5 outils (`evaluer_activite`, `recommander_activites`, `prevoir_frequentation`, `profil_commune`, `lister_activites`). Il décide lui-même quand exécuter le modèle, jusqu'à 4 tours d'outils par message. Les résultats sont aussi renvoyés à l'application, qui les affiche en **cartes** (verdict avec score sur 100, classement, semaine à venir).

## 4. Brancher votre modèle prédictif

1. Compléter `backend/modele/equipe.py` : chargement du modèle, préparation des variables, prédiction. Il faut renvoyer un `ResultatEvaluation` (score 0-100, verdict, facteurs explicatifs, prévisions).
2. Mettre `MODELE_PREDICTIF=equipe` (et `MODELE_EQUIPE_CHEMIN=...`) dans `backend/.env`.

L'agent, l'API et l'application ne changent pas : ils ne dépendent que de l'interface `modele/interface.py`.

## 5. Notes vocales : français, bambara et baoulé

| Brique | Français | Baoulé |
|---|---|---|
| Reconnaissance (STT) | `whisper_api` (OpenAI ou compatible) ou `faster_whisper` (local) | `http` : service spécialisé à brancher |
| Traduction | (inutile) | `deepseek` (qualité à faire valider par des locuteurs) ou `http` |
| Synthèse (TTS) | `edge_tts` (gratuit, voix neuronale) | `http` ou `mms` (modèle local, si un modèle baoulé est disponible) |

**Le baoulé est le point à sécuriser.** Des données vocales existent (Mozilla Common Voice, environ 12 h validées), mais nous n'avons trouvé aucun modèle public fiable couvrant le baoulé de bout en bout. Des acteurs spécialisés proposent la reconnaissance, la traduction et la synthèse du baoulé par API (par exemple Abyshire). Le fournisseur `http` est prévu pour s'y brancher : le format attendu est décrit en tête de `voix/fournisseurs.py`, à adapter en une dizaine de lignes à l'API retenue.

Tant que le baoulé n'est pas configuré, l'application le dit clairement : la note vocale en baoulé est refusée avec un message explicatif, et une réponse demandée en baoulé est donnée en français, avec un avertissement.

Fonctionnement d'une note vocale : enregistrement → transcription → traduction en français si besoin → agent → traduction vers la langue de l'utilisateur → synthèse → lecture automatique dans la conversation. La note du client est supprimée du serveur dès sa transcription.

## 5 bis. Bambara en local (sans internet une fois installé)

Le bambara est très proche du dioula, la langue du commerce en Côte d'Ivoire. Trois modèles ouverts tournent directement sur le PC du backend :

| Brique | Fournisseur (`backend/.env`) | Modèle | Taille | Licence |
|---|---|---|---|---|
| Reconnaissance | `STT_BM=nemo_local` | RobotsMali/soloni-114m-tdt-ctc-v3 (NVIDIA NeMo) | ≈ 0,5 Go | CC-BY-4.0 |
| Traduction fr ↔ bm | `TRAD_BM=nllb_local` | Youssouf0123/bambara-french-nllb (NLLB-600M affiné, deux sens) | ≈ 2,5 Go | CC-BY-NC-4.0, accès libre |
| Synthèse | `TTS_BM=mms` | facebook/mms-tts-bam (tourne bien sur CPU) | ≈ 150 Mo | CC-BY-NC-4.0 |
| Synthèse (option) | `TTS_BM=maliba` | MALIBA-AI/bambara-tts (voix plus naturelle) | ≈ 2 Go | accès conditionnel, **GPU conseillé** |

**Installation (une seule fois) :**

1. Double-cliquez sur `backend/installer_bambara.bat`. Il installe les dépendances (`requirements-bambara.txt`), puis télécharge les modèles dans `backend/modeles_locaux/`. Les trois modèles sont en accès libre : quand un jeton est demandé, appuyez simplement sur Entrée.
2. Relancez le backend, puis choisissez **Bambara** dans l'application (sélecteur en haut du chat ou Réglages).

Pour vérifier : `python telecharger_modeles_bambara.py --verifier`. Pour la voix MALIBA-AI (seule brique qui demande un compte Hugging Face, des conditions acceptées et un jeton) : `pip install maliba_ai`, puis `python telecharger_modeles_bambara.py --maliba` et `TTS_BM=maliba`.

**Bon à savoir :**
- Le premier message en bambara charge les modèles (de 20 à 60 s sur CPU). `PRECHARGER_BAMBARA=1` les charge dès le démarrage du serveur.
- La qualité est celle de la recherche actuelle : environ 48 % de mots erronés en reconnaissance (benchmark arXiv 2602.09785, parole spontanée). Il faut parler distinctement, en phrases courtes. Faites relire les traductions par un locuteur avant la démo.
- **NeMo sous Windows :** si `nemo_toolkit[asr]` ne s'installe pas, deux options. Lancer le backend dans WSL (Ubuntu), où NeMo s'installe sans difficulté. Ou passer à `STT_BM=whisper_local` avec un Whisper fine-tuné bambara, à placer dans `modeles_locaux/` et à indiquer dans `BM_STT_WHISPER_CHEMIN`.
- Les licences « NC » interdisent l'usage commercial : elles conviennent à un prototype de soutenance. Un déploiement chez Orange passerait par un accord avec les auteurs ou par un modèle sous licence commerciale.
- Si un modèle manque, l'application ne plante pas : la réponse arrive en français, avec un avertissement qui indique la commande à lancer.

## 6. Tests

```bash
cd backend && python -m pytest -q       # 10 tests : agent DeepSeek simulé, outils, notes vocales, bambara (modèles simulés), sécurité
cd mobile && npx tsc --noEmit && npx expo lint
```

## Limites

- Prototype : le modèle est **provisoire** et repose sur des **données simulées**. Les budgets et affinités du catalogue d'activités sont des hypothèses à valider avec des commerçants.
- Les sessions de conversation sont gardées en mémoire du serveur (6 h) : prévoir une base pour un usage réel.
- Le logo Orange est utilisé à titre de maquette pour le challenge. Toute diffusion publique doit respecter la charte de marque d'Orange.
