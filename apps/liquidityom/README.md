# Liquidity OM : application web Orange et prestataires Orange Money

Une seule application web, deux espaces selon le compte connecté :

- **Espace prestataire** (agents et cabines Orange Money) : pensé pour le téléphone, il fonctionne aussi sur ordinateur.
- **Console Orange** (administrateur et superviseurs de zone) : vue large, pensée pour l'ordinateur.

Les prévisions viennent du **modèle d'IA entraîné sur nos données**. L'application exécute le modèle XGBoost du pipeline LiquidityOM à chaque changement de date de référence, avec les mêmes calculs que `src/pipeline.py`. L'application est **autonome** : le code du modèle, le modèle entraîné et les données nécessaires sont embarqués dans `moteur_ia/` (environ 4 Mo). Pour utiliser un modèle réentraîné ailleurs, indiquez `OEMI_PIPELINE_DIR=chemin\vers\realisation` dans `.env`.

> Prototype sur **données simulées** : 240 points Orange Money à Abidjan et 13 localités agricoles. La « date de référence » tient lieu d'« aujourd'hui ». Elle est choisie dans la période de test du modèle (juillet → octobre 2026), jamais vue à l'entraînement.

---

## 1. Cas d'usage des prestataires Orange Money

| # | Cas d'usage | Où dans l'application |
|---|---|---|
| P1 | **Savoir si je vais manquer de cash, et quand.** Phrase d'alerte du jour : « Risque de manquer d'espèces dimanche 25 oct. (période de paie, jour de marché) ». | Accueil, bandeau coloré |
| P2 | **Comparer avec ce que j'ai sur mon compte.** Je saisis mes espèces en caisse et mon solde électronique (UV). La prévision est recalculée avec ce solde. | Accueil › Mon solde › Mettre à jour |
| P3 | **Connaître mon autonomie.** Combien de jours mes espèces actuelles tiennent sans recharger. | Accueil › Mon solde |
| P4 | **Voir les jours problématiques** sur 7 jours (modèle d'IA, en %) et sur 30 jours (historique de mon point et de ma commune : paie, veilles de fête, jours de marché). | Accueil › 7 prochains jours ; onglet Jours à risque |
| P5 | **Savoir combien prévoir** : montant à avoir en caisse le matin, prudent dans 9 cas sur 10. Même chose pour les UV, quand les dépôts attendus dépassent le solde électronique. | Détail d'un jour, bandeau |
| P6 | **Comprendre pourquoi** : effet de la paie, des fêtes, du marché, de l'affluence et de l'historique sur la demande du jour. | Détail d'un jour › Pourquoi ? |
| P7 | **Recevoir les alertes d'Orange**, dans l'application et par SMS si c'est activé, avec accusé de lecture. | Onglet Alertes (cloche) |
| P8 | **Demander un réapprovisionnement** en espèces ou en UV, avec le montant prérempli par la prévision, puis suivre la réponse d'Orange. | Onglet Demandes, ou bouton « Demander … » du bandeau |
| P9 | **Trouver un point voisin** peu chargé pour orienter les clients ou échanger espèces et UV. | Accueil › Points proches |

## 2. Cas d'usage d'Orange (administrateur, superviseurs)

| # | Cas d'usage | Où dans l'application |
|---|---|---|
| O1 | **Vue d'ensemble du réseau** : points suivis, ruptures prévues demain et sous 7 jours, points à risque élevé, complément de cash à prévoir, manques d'UV. | Vue réseau |
| O2 | **Carte des points par localité**, colorés par niveau de risque, avec une taille proportionnelle aux retraits prévus. Filtres par localité, type de point et niveau. | Vue réseau |
| O3 | **Savoir quand un compte va manquer d'argent** : pour chaque point, le jour de rupture prévu, le montant à prévoir, l'autonomie et la date de manque d'UV. Tableau triable, recherche, sélection multiple. | Points à risque |
| O4 | **Synthèse par localité** (commune) : nombre de points à risque, ruptures, risque moyen, complément, retraits prévus, demandes en cours. | Localités |
| O5 | **Fiche d'un point** : solde, conseil, risque et retraits de J+1 à J+7, facteurs explicatifs (SHAP), calendrier sur 30 jours, historique sur 30 jours, alertes envoyées et lues, demandes, voisins. | Clic sur un point (carte, liste, tableau) |
| O6 | **Envoyer des alertes** à un point ou à une sélection. Modèles de message (risque de rupture, fin de mois, veille de fête, passage prévu), niveau, envoi par SMS en option. | Fiche › Alerter ; Points à risque › sélection |
| O7 | **Alertes automatiques** issues du modèle : règle (seuil, horizon, localité, UV, SMS), aperçu, puis envoi en un clic. Un point n'est jamais alerté deux fois pour le même jour. | Alertes |
| O8 | **Journal des alertes** : auteur ou origine (modèle), statut du SMS, lue ou non lue. | Alertes |
| O9 | **Traiter les demandes de réapprovisionnement** (planifier, livrer, refuser) avec une réponse. Le prestataire est notifié. | Demandes |
| O10 | **Rééquilibrage** : transferts de cash proposés entre points voisins (moins de 3 km), ou par le super-distributeur. | Rééquilibrage |
| O11 | **Zones agricoles** : indice de potentiel saisonnier (IPS) et besoin de liquidité des semaines à venir (cacao, anacarde). | Zones agricoles |
| O12 | **Exporter** la situation du réseau (CSV, s'ouvre dans Excel). | Bouton Exporter |
| O13 | **Superviseur de zone** : il ne voit et n'alerte que les communes de son périmètre. | Compte `superviseur.sud` |
| O14 | **Paramétrer** la date de référence de la démonstration et le seuil d'alerte (administrateur seulement). | Paramètres |

## 3. Comment les prévisions sont calculées

1. **Modèle d'IA** (XGBoost, `src/models.py`) : pour chaque point et chaque jour de J+1 à J+7, il prévoit les retraits. Il s'appuie sur le calendrier (paie, fêtes, marchés), le flux de population prévu et l'historique du point arrêté à J-7.
2. **Risque de rupture** : la probabilité que les retraits dépassent les espèces du matin plus la moitié des dépôts attendus. Elle est calibrée : un risque de 60 % correspond à environ 60 % de ruptures observées.
   - À J+1, le calcul utilise le **solde réel** du point (déclaré par le prestataire, sinon estimé).
   - Les jours suivants, il suppose que le point repart de son **fonds habituel**. Cela fait ressortir les *jours difficiles en soi*.
3. **Autonomie** : simulation du solde sans aucun réapprovisionnement (espèces − retraits + dépôts, jour après jour).
4. **UV** : le solde électronique baisse avec les dépôts des clients et remonte avec leurs retraits. Un manque est signalé quand les dépôts attendus dépassent le solde disponible.
5. **Au-delà de J+7** : taux de rupture historique du point dans le même contexte calendaire (paie, veille de fête, jour de marché), lissé vers celui de sa commune.

Les niveaux affichés :

| Niveau | Risque de rupture |
|---|---|
| élevé | ≥ 60 % (ou ≥ seuil d'alerte s'il est plus haut) |
| modéré | ≥ 30 % |
| faible | en dessous |

## 4. Lancer l'application

Prérequis : Python 3.10 ou plus récent (3.12 conseillé). Rien d'autre : le modèle et ses données sont dans `moteur_ia/`.

**Windows** : double-cliquez sur `lancer_app_web.bat`, puis ouvrez **http://localhost:8010**.

**Manuellement :**
```bash
cd app_web
pip install -r requirements.txt   # liste autonome
cd backend
python -m uvicorn main:app --host 0.0.0.0 --port 8010
```
Depuis un téléphone sur le même Wi-Fi, ouvrez `http://ADRESSE_IP_DU_PC:8010` (commande `ipconfig`). Si la page ne s'ouvre pas, autorisez le port 8010 dans le pare-feu Windows.

Le premier démarrage prend environ 10 s : création des comptes, puis préparation des variables du modèle. Pour une soutenance, connectez-vous une fois avant de présenter.

**Comptes de démonstration** (affichés sur l'écran de connexion tant que `OEMI_DEMO=1`) :

| Profil | Identifiant | Mot de passe |
|---|---|---|
| Administrateur Orange | `admin.orange` | `Orange2026!` |
| Superviseur (Marcory, Koumassi, Port-Bouët, Treichville) | `superviseur.sud` | `Zone2026!` |
| Prestataire | `OM-ABJ-001` … `OM-ABJ-240` (ex. `OM-ABJ-003`) | PIN `1234` |

**Scénario de démonstration conseillé (5 minutes) :**
1. **Côté Orange**, ouvrez la vue réseau au 23 octobre, puis le pic de jeudi et vendredi (paie et veille de Toussaint). Ouvrez la fiche d'un point en risque élevé et montrez « Pourquoi ? ». Dans Alertes, faites un aperçu sur 2 jours, puis envoyez.
2. **Côté prestataire** (sur téléphone), connectez-vous avec `OM-ABJ-003`. Montrez le bandeau d'alerte et la cloche, mettez à jour le solde et observez la prévision qui change. Ouvrez les jours à risque sur 30 jours, puis envoyez une demande de réapprovisionnement.
3. **Retour côté Orange** : traitez la demande. Le prestataire reçoit la réponse.
4. **Optionnel** : dans Paramètres, passez au 10 septembre (milieu de mois). Le réseau devient calme : le modèle capte bien le calendrier.

## 5. Configuration (`app_web/.env`, à créer depuis `.env.example`)

| Variable | Rôle |
|---|---|
| `OEMI_DEMO` | `1` : comptes et mots de passe de démonstration. `0` : les mots de passe ci-dessous sont obligatoires. |
| `OEMI_ADMIN_MDP`, `OEMI_SUPERVISEUR_MDP`, `OEMI_PIN_AGENTS` | Mots de passe à la création des comptes (premier lancement). |
| `OEMI_DATE_REFERENCE`, `OEMI_SEUIL_ALERTE` | Valeurs par défaut de la démonstration. |
| `SMS_FOURNISSEUR` | `simulation` (défaut, aucun SMS réel), `orange` (API Orange SMS) ou `http` (passerelle générique). |
| `OEMI_PIPELINE_DIR` | (facultatif) dossier d'un pipeline LiquidityOM réentraîné (src/, data/, models/) à utiliser à la place de `moteur_ia/`. |
| `OEMI_DB` | Chemin de la base SQLite (défaut : `app_web/donnees_app/oemi_app.sqlite3`). |
| `OEMI_COOKIE_SECURE` | `1` derrière HTTPS. |

Pour repartir de zéro (comptes, alertes, demandes), arrêtez le serveur et supprimez le dossier `donnees_app/`.

## 6. Architecture

```
app_web/
├── backend/                   API FastAPI : elle sert aussi l'interface
│   ├── main.py                routes /api/agent/*, /api/admin/*, connexion, export
│   ├── moteur.py              exécution du modèle XGBoost, risque, autonomie, UV, calendrier, voisins
│   ├── base.py                SQLite : comptes, sessions, soldes, alertes, demandes, journal
│   ├── securite.py            mots de passe PBKDF2, sessions par cookie, rôles et périmètres
│   ├── notifications.py       SMS : simulation, API Orange SMS ou passerelle HTTP
│   ├── reglages.py            configuration (.env)
│   └── tests/test_app.py      9 tests de bout en bout (modèle réel)
├── moteur_ia/                 copie embarquée du pipeline : src/ (config.py, models.py), data/, models/ (urban_xgb.json)
├── frontend/                  interface sans étape de compilation : HTML, CSS, JavaScript
│   ├── js/app.js              connexion et choix de l'espace selon le rôle
│   ├── js/agent.js            espace prestataire (mobile)
│   ├── js/admin.js            console Orange (vue large)
│   └── vendor/                Leaflet et Chart.js embarqués (licences incluses)
├── requirements.txt, .env.example, lancer_app_web.bat
```
La documentation interactive de l'API est disponible sur `http://localhost:8010/docs`.

**Sécurité :**
- mots de passe hachés (PBKDF2), cookie de session `HttpOnly` et `SameSite=Lax` ;
- blocage pendant 2 minutes après 5 échecs de connexion ;
- un prestataire ne voit que son point, un superviseur que son périmètre ;
- tous les textes saisis sont échappés à l'affichage ;
- journal des actions (connexions, alertes, soldes, demandes).

## 7. Limites et passage en production

- **Données** : tout est simulé. En production, le solde viendrait directement du système Orange Money (API du compte marchand) au lieu d'une déclaration, et les prévisions seraient recalculées chaque nuit sur les données réelles, avec l'autorisation de l'ARTCI.
- **Carte** : le fond de carte (CARTO / OpenStreetMap) demande une connexion internet. Sans internet, les points restent affichés sur un fond gris.
- **SMS** : le mode `orange` suit le format de l'API Orange SMS (developer.orange.com). Vérifiez-le avec votre contrat avant usage, et renseignez les numéros des prestataires (colonne `telephone` de la table `utilisateur`).
- **Comptes** : PIN commun de démonstration. En production, prévoir un PIN par prestataire, sa réinitialisation et idéalement une connexion par OTP.
