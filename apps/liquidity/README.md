# OEMI — Liquidité Orange Money

Application web (API FastAPI en lecture seule + interface React) qui montre :
- **ITL** (indice de tension de liquidité) : risque de rupture de cash des points Orange Money en ville, jour par jour, avec le rééquilibrage proposé entre points voisins ;
- **IPS** (indice de potentiel saisonnier) : besoin de liquidité des zones agricoles rurales (cacao, anacarde), avec les villages OpenStreetMap rattachés aux sous-préfectures.

Toutes les prévisions viennent d'un monde **simulé** (l'interface le dit sur chaque écran). Les données RGPH, OpenStreetMap et WorldPop sont réelles.
Les données sont lues dans la base Neon (schéma `resultats` et tables sources). Ce dossier est indépendant de `oemi-fluxvision`.

## Lancer (sans Node.js)
```bash
cd oemi-liquidity
cp .env.example .env            # puis renseigner DB_HOST, DB_NAME, DB_USER, DB_PASSWORD (ou laisser vide : le .env de OEMI_Membre1_Pipeline est lu)
pip install -r requirements.txt
uvicorn backend.main:app --port 8010
```
Ouvrir **http://localhost:8010**. L'interface construite (`frontend/dist`) est servie par l'API ; la documentation est sur `/docs`.

## Modifier l'interface (Node.js 18+)
```bash
cd frontend && npm install
npm run dev      # http://localhost:5173, relaie /api vers le port 8010
npm run build    # régénère frontend/dist (à committer)
```

## Tests (sans base)
```bash
pip install -r requirements-dev.txt
python -m pytest -q
```

## Structure
- `backend/main.py` : routes `/api/liquidity/*`, `/api/rural/hierarchie`, `/api/rural/localites`, `/api/overview`, `/api/health`.
- `backend/db.py` : connexion à Neon (SSL, IPv4 forcé pour WSL, compte de lecture facultatif).
- `frontend/src/pages/` : `Overview.jsx` et `Liquidity.jsx`. `Map.jsx`, `ui.jsx`, `api.js` et `styles.css` sont des copies de ceux de `oemi-fluxvision`.

## Prérequis côté base
Tables : `resultats.liquidity_*`, `zones_geographiques`, `sim_y1_points`, `sim_y1_transactions_daily`, `v_om_localites`, `v_om_localites_par_sous_prefecture`.
Le pipeline qui les alimente reste dans `OEMI_Membre1_Pipeline` (SQL, chargements, publication des résultats).

## Devenir un dépôt Git
```bash
cd oemi-liquidity
git init -b main
git add . && git commit -m "Liquidité OM : première version autonome"
git remote add origin https://github.com/<compte>/oemi-liquidity.git
git push -u origin main
```
