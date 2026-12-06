# OEMI — plateforme (Flux Vision + Liquidité Orange Money)

Un seul dossier, une seule commande, **deux applications chacune sous sa propre URL** :

| URL | Application |
|---|---|
| `http://localhost:8030/` | accueil : choix de l'application |
| `http://localhost:8030/fluxvision/` | Flux Vision adapté (flux, prévisions, économie locale, territoires, scénario métro, Max it) |
| `http://localhost:8030/liquidity/` | Liquidité Orange Money (ITL, IPS, rééquilibrage, zones sous-desservies) |
| `http://localhost:8030/liquidityom/` | Liquidity OM (Bony) : espace prestataires Orange Money + console Orange, modèle XGBoost embarqué, base SQLite propre |
| `/fluxvision/docs`, `/liquidity/docs`, `/liquidityom/docs` | documentation de chaque API |

Dans chaque application, la barre latérale a un lien « Ouvrir … » vers l'autre application et un lien « Accueil OEMI ».

## Lancer

```bash
cd oemi-plateforme
source ~/oemi/bin/activate
pip install -r requirements.txt
cp .env.example .env        # puis renseigner DB_HOST, DB_NAME, DB_USER, DB_PASSWORD (une seule fois pour les deux applications)
uvicorn gateway:app --port 8030
```

Si `.env` est absent, le `.env` du dossier `OEMI_Membre1_Pipeline` est lu (transition).

## Organisation

```
oemi-plateforme/
  gateway.py        accueil + montage des deux applications (/fluxvision, /liquidity)
  accueil.html      page d'accueil
  apps/
    fluxvision/     backend/ (API), frontend/ (React, dist déjà construit), maxit/ (conseiller Max it), tests/
    liquidity/      backend/ (API), frontend/ (React, dist déjà construit), tests/
    liquidityom/    application de Bony (branche LiquidityOM_OEMI) : backend/, frontend/, moteur_ia/ ; voir son README.md
  tests/            tests de la plateforme
```

Chaque application reste autonome : `cd apps/fluxvision && uvicorn backend.main:app --port 8020` (ou `apps/liquidity`, port 8010).
Les chemins du frontend sont relatifs, donc la même version construite marche seule ou sous `/fluxvision/` et `/liquidity/`.

## Tests

```bash
python -m pytest -q                       # plateforme
cd apps/fluxvision && python -m pytest -q # une application (idem apps/liquidity)
```

## Modifier une interface

```bash
cd apps/fluxvision/frontend && npm install && npm run build   # reconstruit dist/
```
`npm run dev` : serveur de développement (relaie `/api` vers 8020 pour fluxvision, 8010 pour liquidity).

## Charte graphique

Flux Vision reprend la charte de Liquidity OM (colonne noire, barre haute blanche, cartes à ombre légère, indicateurs à liseré orange, tableaux à en-tête souligné, boutons noirs, palette orange / rouge / jaune / vert). Elle est définie dans `apps/fluxvision/frontend/src/styles.css`, avec les mêmes variables que `apps/liquidityom/frontend/css/style.css`.

## Max it (conseiller mobile)

Il reste un service à part (`apps/fluxvision/maxit/backend`, port 8001) : `uvicorn main:app --port 8001`.
La clé `DEEPSEEK_API_KEY` se met dans `apps/fluxvision/maxit/backend/.env`.

## Liquidity OM (Bony)

Copie de la branche `LiquidityOM_OEMI` dans `apps/liquidityom/`. Seul changement : les chemins `/api/...` et `/static/...` du frontend sont devenus relatifs (`./api/...`), pour qu'elle marche sous `/liquidityom/` comme seule. Comptes de démonstration, scénario et configuration : `apps/liquidityom/README.md`.
Écran ajouté par la plateforme : **Territoires & villages** (console Orange) — communes d'Abidjan, villes et villages OSM et fréquentation Flux Vision, lus dans Neon via l'API de Flux Vision (`/liquidityom/api/admin/territoires`, comptes Orange seulement). Cet écran est la seule partie de Liquidity OM qui a besoin de Neon, et il n'existe que sous la plateforme.
Le reste n'utilise pas Neon : le modèle et ses données sont dans `moteur_ia/`, les comptes et alertes dans une base SQLite créée au premier lancement (`donnees_app/`, non versionnée). Le premier démarrage prend environ 10 s.
Seule : `cd apps/liquidityom/backend && python -m uvicorn main:app --port 8012` (tests : `python -m pytest -q`).
