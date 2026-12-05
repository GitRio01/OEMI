# OEMI — plateforme (Flux Vision + Liquidité Orange Money)

Un seul dossier, une seule commande, **deux applications chacune sous sa propre URL** :

| URL | Application |
|---|---|
| `http://localhost:8030/` | accueil : choix de l'application |
| `http://localhost:8030/fluxvision/` | Flux Vision adapté (flux, prévisions, économie locale, territoires, scénario métro, Max it) |
| `http://localhost:8030/liquidity/` | Liquidité Orange Money (ITL, IPS, rééquilibrage, zones sous-desservies) |
| `/fluxvision/docs`, `/liquidity/docs` | documentation de chaque API |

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

## Max it (conseiller mobile)

Il reste un service à part (`apps/fluxvision/maxit/backend`, port 8001) : `uvicorn main:app --port 8001`.
La clé `DEEPSEEK_API_KEY` se met dans `apps/fluxvision/maxit/backend/.env`.
