# OEMI — Flux Vision adapté (avec Max it)

Application web (API FastAPI en lecture seule + interface React) pour l'intelligence territoriale à Abidjan :
- fréquentation **redressée du multi-SIM** et de la part de marché, sur grille H3, avec seuil de confidentialité (K ≥ 50) ;
- **indice d'activité économique** (IAE) par commune, prévision à 14 jours, détection d'anomalies, **scénario métro** ;
- **territoires et villages** (OpenStreetMap) rattachés aux sous-préfectures ;
- **restitution Max it** : maquette mobile pour les commerçants (voir `maxit/` ci-dessous).

Toutes les données sont **synthétiques** : aucune donnée Orange réelle, aucune donnée individuelle. Ce dossier est indépendant de `oemi-liquidity`.

## Lancer (sans Node.js)
```bash
cd oemi-fluxvision
cp .env.example .env            # puis renseigner DB_* (ou laisser vide : le .env de OEMI_Membre1_Pipeline est lu)
pip install -r requirements.txt
uvicorn backend.main:app --port 8020
```
Ouvrir **http://localhost:8020**.

## Modifier l'interface (Node.js 18+)
```bash
cd frontend && npm install
npm run dev      # http://localhost:5173, relaie /api vers le port 8020
npm run build    # régénère frontend/dist (à committer)
```

## Tests (sans base)
```bash
pip install -r requirements-dev.txt
python -m pytest -q
```

## Structure
- `backend/main.py` : routes `/api/flux/*`, `/api/overview`, `/api/health`. `backend/db.py` : connexion à Neon.
- `frontend/src/pages/` : `Overview.jsx` et `Flux.jsx` (onglets : redressement, prévisions, IAE, territoires & villages, scénario métro, restitution Max it, gouvernance).
- `maxit/` : l'application mobile Max it (conseiller IA Akissi) de Bony, voir ci-dessous.

## Max it (`maxit/`)
Copie de la branche `AppMobileFluxVision` : `maxit/backend` (API de l'agent IA, port 8001) et `maxit/mobile` (application Expo). Son propre README est dans `maxit/README.md`.
```bash
cd maxit/backend
cp .env.example .env
pip install -r requirements.txt
python -m uvicorn main:app --host 0.0.0.0 --port 8001
```
Dans l'application web, saisir `http://localhost:8001` dans Réglages (le port 8000 est souvent pris par d'autres projets).

État de l'intégration :
1. **Fait** : Max it est rangé dans ce dossier ; il fonctionne seul sur son port.
2. **À faire** : relier l'onglet « Restitution Max it » au conseiller (route `/api/maxit/chat` dans `backend/main.py`, qui relaie vers le port 8001).
3. **À faire** : générer `maxit/backend/donnees/communes.json` à partir des tables `resultats.flux_*` de Neon, pour que le conseiller et le tableau de bord affichent les mêmes chiffres.
4. **Plus tard** : brancher le modèle de l'équipe dans `maxit/backend/modele/equipe.py`.

## Prérequis côté base
Tables `resultats.flux_*` (estimations, prévisions, anomalies, IAE, redressement, métriques) et `v_om_localites`. Le pipeline qui les alimente reste dans `OEMI_Membre1_Pipeline`.

## Devenir un dépôt Git
```bash
cd oemi-fluxvision
git init -b main
git add . && git commit -m "Flux Vision : première version autonome"
git remote add origin https://github.com/<compte>/oemi-fluxvision.git
git push -u origin main
```
