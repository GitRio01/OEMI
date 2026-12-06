# Application mobile : Conseiller Max it (prototype)

Application Expo (SDK 58, React Native, Expo Router), avec un thème sombre inspiré de Max it.

```bash
npm install
npx expo start          # scanner le QR code avec Expo Go (même Wi-Fi que le PC du backend)
npx expo start --web    # version navigateur pour une démonstration sur écran
```

| Écran | Contenu |
|---|---|
| Accueil | Accès au conseiller, services rapides, cartes des communes pilotes |
| Conseiller IA | Conversation avec Akissi : texte, notes vocales, choix de la commune et de la langue (FR / baoulé), cartes de verdict |
| Mes analyses | Historique des projets évalués |
| Réglages | Adresse du serveur et test de connexion, réponses vocales, langue, effacement des données |

Code : `src/app/` (écrans), `src/components/` (cartes, lecteur audio, en-tête), `src/lib/` (API, état, thème).
Le backend et la configuration de l'IA sont décrits dans `../README.md`.
