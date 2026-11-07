# Guide pas à pas — exécuter la tâche du Membre 1 (PostgreSQL + PostGIS, Windows)

Objectif : à la fin, vous avez une base **oemi** remplie (zones, population RGPH 2021 réelle, OSM, mobilité synthétique étiquetée),
un **rapport qualité**, et les livrables du Membre 1 prêts à remettre. Comptez 1 h pour les étapes 1 à 7 (hors téléchargements).

Convention : les blocs `PowerShell` se tapent dans **Windows PowerShell** ouvert dans le dossier du projet ; les blocs `SQL`
se collent dans **pgAdmin → Query Tool** (clic droit sur la base `oemi` → *Query Tool*).

---
## Étape 1 — Préparer le dossier
1. Décompressez l'archive, par ex. dans `C:\Projets\OEMI_Membre1_Pipeline` (évitez OneDrive et les chemins avec accents).
2. Ouvrez PowerShell dans ce dossier : dans l'Explorateur, tapez `powershell` dans la barre d'adresse puis Entrée.

## Étape 2 — Installer PostgreSQL et PostGIS (une seule fois)
1. Téléchargez l'installateur **PostgreSQL 15 ou 16 pour Windows** (EnterpriseDB) et lancez-le.
2. Cochez : *PostgreSQL Server*, *pgAdmin 4*, *Command Line Tools*, *Stack Builder*. Port : **5432**.
3. **Notez le mot de passe** demandé pour l'utilisateur `postgres` : vous en aurez besoin à l'étape 5.
4. En fin d'installation, laissez *Stack Builder* s'ouvrir → choisissez votre serveur PostgreSQL → **Spatial Extensions → PostGIS 3.x Bundle** → installez.
   Si l'installeur demande d'enregistrer les variables d'environnement (GDAL/PROJ), répondez **Oui** ; s'il propose de créer une base spatiale de démonstration, répondez **Non**.
5. Vérification : ouvrez **pgAdmin 4** → *Servers → PostgreSQL* → saisissez le mot de passe. Si la connexion réussit, le serveur tourne.
   (Sinon : *Services Windows* → service `postgresql-x64-16` → *Démarrer*.)

## Étape 3 — Installer Python et les dépendances
1. Python **3.11 ou 3.12** depuis python.org (cochez *Add python.exe to PATH*). Vérifiez : `py --version`.
2. Dans PowerShell, à la racine du projet :
```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```
Si PowerShell refuse d'activer l'environnement (« l'exécution de scripts est désactivée ») :
`Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`, répondez `O`, puis relancez l'activation.
Le prompt doit afficher `(.venv)`.

## Étape 4 — Forcer l'UTF-8 (évite les erreurs d'accents sous Windows)
```powershell
$env:PYTHONUTF8 = "1"
```
À retaper à chaque nouvelle fenêtre PowerShell (ou ajoutez la variable dans les variables d'environnement Windows).

## Étape 5 — Renseigner la connexion
```powershell
copy config\.env.example .env
notepad .env
```
Modifiez **uniquement** :
* `DB_PASSWORD=` → le mot de passe de l'étape 2 (sans guillemets ni espaces autour du `=`).
* `HTTP_USER_AGENT=` → remplacez `votre.email@exemple.ci` par votre e-mail (obligatoire pour être poli avec OpenStreetMap).
* Laissez `DB_NAME=oemi`, `DB_USER=postgres`, `DB_PORT=5432`.
* `PILOT_COMMUNES=Cocody,Marcory,Plateau` : à modifier après validation des 3 communes pilotes (jalon J1).
* `ORANGE_DATA_AUTHORIZED=false` : **ne pas toucher** sans autorisation écrite d'Orange.

## Étape 6 — Premier lancement (sans Internet)
```powershell
python src\run_pipeline.py --offline --with-synthetic
```
Ce que fait la commande, dans l'ordre : lit les résultats RGPH 2021 → crée la base `oemi` si elle n'existe pas → active PostGIS →
crée les tables → génère la mobilité **synthétique** (fictive) → charge, contrôle et trace.

Résultat attendu (dernières lignes) :
```
INFO Run xxxxxxxxxxxx : PARTIAL — chargé=2044 rejeté=0 (rapport : data/processed/quality_report.md)
```
**PARTIAL est normal** à ce stade : il signale des avertissements (OSM, portails, enquêtes et Orange pas encore fournis ; millésime 2021 ;
écarts d'arrondi de 1 unité dans le tableau officiel). Ce n'est pas une erreur. Seul `FAILED` doit vous alerter.

Si une erreur s'affiche, le message dit quoi faire (mot de passe, service arrêté, PostGIS manquant). Voir « Dépannage » plus bas.

## Étape 7 — Vérifier que tout est bien chargé
Dans pgAdmin → base `oemi` → *Query Tool*, exécutez :
```sql
SELECT PostGIS_Version();                                  -- doit renvoyer une version, ex. 3.4 ...
SELECT COUNT(*) FROM zones_geographiques;                  -- 14
SELECT SUM(population_total) FROM population_territoriale; -- 6 321 017
SELECT zone_code, zone_name, population_total, households, is_pilot
FROM v_zone_overview ORDER BY population_total DESC;      -- 14 lignes ; Cocody, Marcory, Plateau : is_pilot = true
SELECT data_status, COUNT(*) FROM mobilite_agregee GROUP BY 1;   -- SYNTHETIC | 2016
SELECT dataset_name, check_name, status, details FROM v_derniere_execution_qualite ORDER BY status DESC;
```
Ouvrez aussi `data/processed/quality_report.md` (tableau lisible des contrôles) : c'est un **livrable**.

## Étape 8 — Collecter les données réelles sur Internet
Avec une connexion stable (≈ 5 à 20 min) :
```powershell
python src\run_pipeline.py --offline --with-osm --with-boundaries --with-inventory --with-synthetic
```
* **OSM** (`--with-osm`) : pour chaque commune pilote, trouve sa limite administrative (Nominatim) puis télécharge commerces, marchés,
  pharmacies, banques, santé, éducation, transport et routes principales (Overpass). Fichiers : `data/raw/osm/osm_CI-ABJ-*.json`.
  Si le serveur répond 429/504 (surchargé), le script réessaie seul ; si ça échoue, patientez 15 minutes et relancez **uniquement** :
  `python src\extract_osm.py --communes Cocody` puis `python src\load_all.py`.
  Pour les 14 unités du district : `python src\extract_osm.py --all-district` (long ; à faire en dernier).
* **Limites** (`--with-boundaries`) : geoBoundaries. Si le fichier n'est pas obtenu, **pas de blocage** : la limite OSM récupérée à l'étape précédente sert de repli.
* **Inventaire** (`--with-inventory`) : liste les jeux de data.gouv.ci et HDX dans `data/raw/open_portals/inventaire_open_data_*.csv`.
  Ouvrez ce fichier dans Excel. S'il est **vide**, le script n'a pas reconnu l'API de data.gouv.ci (non vérifiée) : parcourez le site à la main
  et notez les jeux utiles (marchés, équipements, limites) avec leur licence.

Vérifiez ensuite :
```sql
SELECT category, COUNT(*) FROM lieux_osm GROUP BY 1 ORDER BY 2 DESC;
SELECT zone_code, geom_source, ST_IsValid(geom) AS valide, ROUND((ST_Area(geom::geography)/1e6)::numeric,1) AS km2
FROM zones_geographiques WHERE geom IS NOT NULL;
SELECT zone_code, area_km2, densite_hab_km2, n_commerce_alimentaire, n_marches, n_pharmacies FROM v_zone_overview WHERE is_pilot;
```
Contrôle visuel recommandé : dans QGIS, *Couche → Ajouter → Couche PostGIS* (base `oemi`, tables `zones_geographiques` et `lieux_osm`) :
les points doivent tomber dans Abidjan, pas dans l'océan.

## Étape 8 bis — Exploiter les fichiers JSON d'OSM (texte, liens) et l'inventaire HDX
**Comprendre un fichier `data/raw/osm/osm_CI-ABJ-*.json`.** Il contient : (1) des métadonnées (`query`, `license`, `retrieved_at`) ; (2) `boundary_geojson`,
la limite de la commune ; (3) `elements` : un objet par lieu, avec `lat/lon` (ou `center` pour une voie) et un dictionnaire `tags` de texte libre
(`name`, `brand`, `opening_hours`, `website`, `wikipedia`, `source`, `note`…). **Vous n'avez pas à extraire cela à la main** : `load_all.py` l'a déjà
transformé en lignes de `lieux_osm` (catégorie, nom, coordonnées, géométrie PostGIS, zone) et a gardé tous les tags dans `tags_json`.

**Ce qui sert au projet** (cas d'usage supermarché) : la **catégorie**, la **position**, le **nom** et la **marque/enseigne** (pour distinguer les concurrents),
et, quand ils existent, `opening_hours`, `addr:street` et `website` (preuves qu'un commerce est actif). **Ce qui ne sert pas** : les liens `wikipedia`,
`wikidata`, `source`, `note`, `description` — conservés pour l'audit, à ne pas « scraper » (inutile et hors périmètre).

**Procédure.**
1. Mettez à jour les fichiers (`sql/03_osm_detail.sql`, `src/load_all.py`, `src/filter_inventory.py`) puis rechargez : `python src\load_all.py` (idempotent, pas de doublon).
   Cela crée trois vues : `v_osm_detail` (tags utiles en colonnes), `v_osm_qualite_tags` (complétude), `v_concurrence_supermarche`.
2. Dans pgAdmin → Query Tool :
```sql
-- a) Quels tags existent réellement dans vos données ? (pour décider quoi extraire de plus)
SELECT k AS tag, COUNT(*) AS n
FROM lieux_osm, LATERAL jsonb_object_keys(tags_json::jsonb) AS k
GROUP BY k ORDER BY n DESC LIMIT 30;

-- b) Qualité des attributs par catégorie (à citer dans le rapport : limites des données OSM)
SELECT zone_code, category, n, pct_nom, pct_horaires, pct_site_web
FROM v_osm_qualite_tags WHERE zone_code IN ('CI-ABJ-COCODY','CI-ABJ-MARCORY','CI-ABJ-PLATEAU') ORDER BY zone_code, n DESC;

-- c) Liste des supermarchés d'une commune, avec les infos utiles
SELECT name, brand, operator, addr_street, opening_hours, website
FROM v_osm_detail WHERE shop = 'supermarket' AND zone_code = 'CI-ABJ-COCODY' ORDER BY name;

-- d) Indicateur de présélection pour les membres 2 et 3 (jamais une prévision de rentabilité)
SELECT zone_name, population_total, n_supermarches, n_commerces_proximite, n_marches, hab_par_supermarche
FROM v_concurrence_supermarche WHERE is_pilot;
```
3. Un tag manque ? Ajoutez une ligne dans `sql/03_osm_detail.sql` (ex. `t.j ->> 'phone' AS phone` n'est pas utile ; `t.j ->> 'cuisine'` si vous étudiez les restaurants) puis relancez `load_all.py`.
4. Export pour les autres membres : dans pgAdmin, exécutez la requête puis *Save results to file* (CSV), ou donnez-leur l'accès aux vues.
5. **À écrire dans le rapport** : beaucoup d'objets OSM n'ont pas de nom, d'horaires ou de site (voir `v_osm_qualite_tags`) ; OSM est une base collaborative,
   potentiellement incomplète ou obsolète (limite déjà listée au CDC §13.2).

**Inventaire HDX (2 541 ressources, mondial).** Ne le lisez pas en entier :
```powershell
python src\filter_inventory.py
```
Ouvrez `data/raw/open_portals/inventaire_filtre.csv` (Excel) : seules les ressources Côte d'Ivoire/Abidjan aux formats exploitables restent, triées par score.
Téléchargez à la main 2 à 5 jeux **utiles** (limites administratives, population, équipements de santé), vérifiez la **licence**, et notez-les dans `docs/DATA_CATALOG.md`.
Un jeu de limites en GeoJSON peut remplacer/compléter les polygones des zones ; un CSV de marchés ou d'équipements se normalise dans `public_assets.csv` (étape 9).

**data.gouv.ci : erreur 404.** Le portail ne répond pas aux API testées : c'est une limite connue, pas une panne chez vous. Parcourez le site à la main,
cherchez « marché », « commune », « recensement », « équipement », et notez dans `DATA_CATALOG.md` chaque jeu trouvé (titre, producteur, licence, URL, date) —
même s'il n'est pas téléchargeable, c'est l'inventaire attendu à la semaine 2.

## Étape 8 ter — Charger les sources complémentaires déjà préparées
Cette étape est distincte de la fusion des nouveaux CSV de la racine (étape 8 quater).
Elle charge les fichiers complémentaires déjà déposés dans `data/raw/` : WorldPop, Overture Maps et GTFS;
les antennes et indicateurs externes restent optionnels.

1. Vérifiez que l'étape 6 a créé la base et les zones; les polygones de l'étape 8 améliorent le rattachement spatial.
2. Les dépendances sont déjà listées dans `requirements.txt`. Après leur installation, exécutez :
```powershell
python src\run_extra.py --skip-collect
```
Utilisez `python src\run_extra.py` si vous souhaitez aussi tenter les téléchargements réseau. Un échec de collecte n'est pas
un échec du chargement des fichiers déjà présents.
3. Consultez `data/processed/quality_report_extra.md`. Les sources absentes sont signalées WARNING et ne sont pas inventées.
   WorldPop reste une estimation; GTFS peut être soumis à des conditions non commerciales; vérifiez les licences de chaque version.
4. Si les téléchargements automatiques échouent, déposez les fichiers manuellement :

| Source | Où déposer | Précaution |
|---|---|---|
| WorldPop | `data/raw/worldpop/` (GeoTIFF `.tif`) | Prendre Côte d'Ivoire, WGS84 et année indiquée dans le nom; comparaison RGPH indicative seulement. |
| Overture Places/Bâtiments | `data/raw/overture/` (Parquet généré par `collect_extra.py`) | Relancer `python src\collect_extra.py overture`; ne pas remplacer les fichiers existants sans `--force`. |
| GTFS Abidjan | `data/raw/gtfs/` (`.zip` avec `stops.txt`, `routes.txt`) | Vérifier les conditions de réutilisation, notamment toute restriction non commerciale. |
| OpenCelliD | `data/raw/opencellid/` (`.csv`/`.csv.gz`) | Jeton requis; MCC 612; positions contributives estimées et licence à vérifier. |
| Antennes D4D | `data/raw/d4d/` (`.tsv`/`.csv`) | Accès soumis aux conditions du challenge; ne pas redistribuer. |
| Indicateurs ARTCI/ANStat | `data/raw/indicateurs_externes/indicateurs_externes.csv` | Copier le modèle `data/templates/indicateurs_externes.csv`; source et URL obligatoires. |

Après dépôt manuel, relancez `python src\load_extra.py`. Les tables ajoutées par cette étape sont `population_grille`
(cellules, `geom_utm`), `batiments_overture` (empreintes résumées), `lieux_overture` (POI et catégorie rapprochée),
`arrets_transport`/`lignes_transport` (GTFS), `antennes_reseau` et `indicateurs_externes`.

Vérifications minimales dans pgAdmin :
```sql
SELECT 'population_grille' AS table_name, COUNT(*) FROM population_grille
UNION ALL SELECT 'batiments_overture', COUNT(*) FROM batiments_overture
UNION ALL SELECT 'lieux_overture', COUNT(*) FROM lieux_overture
UNION ALL SELECT 'arrets_transport', COUNT(*) FROM arrets_transport
UNION ALL SELECT 'antennes_reseau', COUNT(*) FROM antennes_reseau
UNION ALL SELECT 'indicateurs_externes', COUNT(*) FROM indicateurs_externes;
SELECT * FROM v_zone_features ORDER BY is_pilot DESC, pop_rgph_2021 DESC;
SELECT * FROM v_population_grille_zone ORDER BY zone_code;
SELECT retrouve_dans_overture, COUNT(*) FROM v_concordance_osm_overture GROUP BY 1;
SELECT run_id, dataset_name, check_name, status, details FROM v_qualite_globale ORDER BY run_id, status DESC;
```
Un faible rattachement à une zone signifie souvent que les polygones ne sont pas encore chargés. Un ratio WorldPop/RGPH
hors de 0,7–1,3 est un avertissement à analyser, pas une valeur à corriger arbitrairement.

## Étape 8 quater — Analyser et fusionner les nouveaux fichiers de la racine
Le pipeline utilise trois chargeurs spécialisés : les fichiers tabulaires, les indicateurs vérifiés extraits des PDF,
et les couches géographiques du GeoPackage. Chaque chargeur produit son rapport; aucun ne remplace ni ne supprime
une ligne existante.

1. Depuis le dossier `OEMI_Membre1_Pipeline`, exécutez d'abord la simulation sans écriture en base :
```powershell
python src\merge_new_data.py
```
2. Lisez `data/processed/merge_report.md` (rapport humain) et `data/processed/merge_report.json` (détails par fichier).
   Le rapport distingue lignes source, doublons, rejets, enregistrements candidats, table cible et transformation.
3. Le schéma existant a des clés uniques et des contraintes de domaine (notamment 14 zones Abidjan, niveaux de zone fermés,
   clés OSM, sources, mobilité et catégories OSM). Les nouvelles séries nationales/régionales et leurs catégories ne sont pas
   des communes, des équipements géolocalisés, ni des catégories OSM. Elles vont dans `observations_complementaires`, créée
   de façon additive par `sql/06_merge_new_data.sql`; aucun `CHECK` existant n'est élargi.
4. Vérifiez les intitulés, valeurs, périodes et licences, puis seulement si le rapport est acceptable, lancez :
```powershell
python src\merge_new_data.py --apply
```
Le chargeur exécute uniquement des `INSERT ... ON CONFLICT DO NOTHING`. Il ne contient aucun `UPDATE`, `DELETE` ou
remplacement de données. Le code `record_key` stable détecte aussi les observations déjà insérées lors d'une exécution précédente.
5. Cette fusion tabulaire couvre Accidents du travail, Budget de l'État, abonnés télécom/PEPT, fréquentation des musées, métadonnées régionales,
   électrification rurale, résultats PSGouv, répartition urbain/rural RGPH et les métadonnées de jeux data.gouv.ci.
   Les vues filtrées du portail sont dédoublonnées sur `Identifiant`; le CSV budget est canonique si le classeur est son miroir.
6. Les domaines proposés (`SOCIAL_SANTE_TRAVAIL`, `ECONOMIE_FINANCES`, `TELECOMMUNICATIONS`, `CULTURE_TOURISME`,
   `DEMOGRAPHIE_TERRITOIRE`, `ENERGIE`, `PROGRAMMES_PUBLICS`, `DEMOGRAPHIE`) ne modifient pas les catégories existantes.
   Les dates de référence absentes restent NULL. Les valeurs à contrôler ou les lignes incomplètes sont visibles dans le rapport.
7. Pour les PDF, examinez d'abord `data/processed/pdf_merge_report.md`, puis lancez le chargeur dédié :
```powershell
python src\load_pdf_supplements.py
python src\load_pdf_supplements.py --apply
```
   Les 54 observations retenues sont tracées par source, page/table, période, géographie et unité dans
   `observations_complementaires`; les indicateurs agrégés ne sont pas ventilés artificiellement par commune.
8. Pour le GeoPackage, vérifiez `data/processed/geofabrik_merge_report.md`, puis lancez :
```powershell
python src\load_geofabrik_abidjan.py --ogr2ogr "C:\chemin\vers\ogr2ogr.exe"
python src\load_geofabrik_abidjan.py --apply --ogr2ogr "C:\chemin\vers\ogr2ogr.exe"
```
   GDAL/`ogr2ogr` doit être installé avec les pilotes GeoPackage et CSV; le chargeur utilise aussi la connexion PostGIS
   configurée dans `.env`. Le mode sans `--apply` mesure les candidats et écrit un rapport, sans insérer de lignes.
   Le chargeur applique le contour PostGIS d'Abidjan, écarte les objets déjà présents dans `lieux_osm` et insère
   les géométries des quatre couches retenues dans `osm_geofabrik_features` (`sql/07_osm_geofabrik_features.sql`).
   Lors de la fusion vérifiée, 76 813 entités ont été ajoutées; les vues historiques basées sur `lieux_osm` ne sont pas
   modifiées automatiquement. Les couches bâtiments/polygones et le PBF national restent exclus.

## Étape 9 — Ajouter les données saisies à la main
1. **Équipements publics** (marchés, etc., depuis data.gouv.ci ou une mairie) : copiez `data/templates/public_assets.csv` vers
   `data/raw/open_portals/public_assets.csv` et remplissez-le (colonnes obligatoires : `external_id`, `asset_type`, `commune` ;
   `latitude`/`longitude` ou `geom_wkt` en WGS84). Notez la source et la licence dans `docs/DATA_CATALOG.md`.
2. **Enquêtes de terrain** : suivez `docs/FIELD_SURVEY_PROTOCOL.md`, remplissez `data/raw/field_surveys/field_surveys.csv`
   (modèle dans `data/templates/`). **Aucune donnée personnelle** : le chargeur refuse tout fichier qui en contient.
3. Relancez `python src\load_all.py` ; les lignes invalides sont écrites dans `data/rejected/` avec leur motif.
4. **Orange** : `data/raw/orange_aggregated.csv` n'est chargé que si Orange l'autorise par écrit **et** `ORANGE_DATA_AUTHORIZED=true`.
   Tant que ce n'est pas le cas, le fichier est bloqué (statut `BLOCKED`, contrôle en `FAIL` volontaire).

### Si vous n'avez ni enquête de terrain ni données Orange (votre situation)
C'est prévu par le cahier des charges (§13.1) et le pipeline le gère : laissez les fichiers absents et `ORANGE_DATA_AUTHORIZED=false`.
Le rapport qualité affichera « Non fournie » (⚠ WARNING) pour `field_surveys` et `orange_agg` : **c'est normal et honnête**, ne le masquez pas.
* **Rédigez les trois niveaux de données** (§13.1) : (1) observées publiques = RGPH 2021, OSM, limites ; (2) terrain = aucune ; (3) synthétique = test du pipeline uniquement.
  Précisez que la démonstration prouve l'architecture et les méthodes et **ne mesure pas les flux réels des abonnés Orange**.
* **Prévenez les membres 2 et 3** : la mobilité n'est que simulée (`data_status='SYNTHETIC'`) ; leurs prévisions ne doivent pas être présentées comme réelles.
* **Remplacer l'enquête par une vérification documentaire** (à présenter comme telle, pas comme du terrain) : tirez 20 à 30 supermarchés des communes pilotes
  (`v_osm_detail`), vérifiez-les avec une source indépendante (site officiel de l'enseigne, annuaire), puis saisissez-les dans `data/raw/field_surveys/field_surveys.csv`
  avec `observation_type = verif_documentaire_commerce`, `protocol_version = DESK-v1`, `notes = « vérifié sur <source> »` et la valeur 1 (existe) ou 0 (introuvable/fermé).
  Le taux de concordance mesure la fiabilité d'OSM. Aucune donnée personnelle.
* **Orange** : si vous voulez garder une chance d'accès, envoyez une demande écrite (finalité, données agrégées uniquement, seuils de confidentialité) ; sans réponse, le plan B ci-dessus suffit.

## Étape 10 — Talend (partie « ETL » du cahier des charges)
L'ETL de référence est déjà en Python (il fait foi et il est testé). Pour la partie Talend :
1. Installez Talend Open Studio for Data Integration avec le JDK demandé par votre version (à ma connaissance, Qlik a arrêté la distribution
   gratuite début 2024 : utilisez la version fournie par votre établissement ; sinon, présentez le pipeline Python comme ETL de référence et Talend comme maquette).
2. Téléchargez le pilote JDBC `postgresql-42.x.jar` et enregistrez-le dans Talend (*Modules*).
3. Créez le contexte `OEMI` et la connexion *Metadata → Db Connections → PostgreSQL* (voir `docs/TALEND_JOB_SPEC.md`), puis *Retrieve Schema* sur les tables.
4. Construisez les jobs dans cet ordre : `JOB_00_ZONES` → `JOB_01_ANSTAT` → `JOB_02_OSM` → `JOB_03_PUBLIC` → `JOB_04_SURVEY` → `JOB_05_ORANGE` → `JOB_06_SYNTHETIC` → `JOB_99_QUALITY`, puis `JOB_OEMI_MASTER`.
5. Critère de réussite : sur la même base vide, les comptages Talend = ceux du run Python (`SELECT run_id, loaded_count FROM etl_runs ORDER BY started_at DESC;`).
6. Exportez les jobs dans le dossier `talend/` (clic droit → *Export items*).

## Étape 11 — Sauvegarder
```powershell
& "C:\Program Files\PostgreSQL\16\bin\pg_dump.exe" -U postgres -d oemi -Fc -f sauvegarde_oemi.dump
```
(adaptez `16` à votre version). Restauration : `createdb -U postgres oemi_restauration` puis `pg_restore -U postgres -d oemi_restauration sauvegarde_oemi.dump`.
Ne mettez pas `.env` ni `data/raw` restreints dans un dépôt public.

## Étape 12 — Lancer les tests (facultatif mais recommandé)
```powershell
python -m pytest -q tests
```
Résultat attendu : `20 passed`. Les tests créent puis suppriment une base jetable `oemi_test` ; ils ne touchent pas à `oemi`.

---
## Dépannage (message → cause → action)
| Message | Cause | Action |
|---|---|---|
| `Mot de passe PostgreSQL refusé` | `DB_PASSWORD` incorrect | Corriger `.env` (mot de passe de l'étape 2) |
| `PostgreSQL ne répond pas sur 127.0.0.1:5432` | service arrêté ou autre port | Démarrer le service ; vérifier le port dans pgAdmin → Propriétés |
| `L'extension PostGIS n'est pas installée` | Stack Builder non exécuté | Refaire l'étape 2.4 puis relancer |
| `psql` / `pg_dump` introuvable | dossier `bin` absent du PATH | Utiliser le chemin complet (étape 11) ou pgAdmin |
| `ModuleNotFoundError` | environnement non activé | `.\.venv\Scripts\Activate.ps1` puis `pip install -r requirements.txt` |
| Overpass `429` / `504` | serveur public surchargé | Attendre, relancer `extract_osm.py` pour une commune à la fois |
| Famille « Non fournie » dans le rapport | fichier absent ou collecte non lancée | Normal tant que l'étape correspondante n'est pas faite |
| `colonnes potentiellement personnelles` | fichier d'enquête avec nom/téléphone | Supprimer ces colonnes (règle RGPD / loi 2013-450) |

## Livrables du Membre 1 et où les trouver
| Livrable (CDC §8, §11, §12) | Fichier / table | Quand |
|---|---|---|
| Catalogue des sources | `docs/DATA_CATALOG.md`, table `source_catalog` | S2 |
| Jeux de données bruts | `data/raw/` (non modifiés, empreinte sha256 en base) | S2 |
| Pipeline ETL | `src/*.py`, `docs/TALEND_JOB_SPEC.md`, `talend/` | S3 |
| Base PostgreSQL/PostGIS | base `oemi`, `sql/01_schema_postgresql.sql`, sauvegarde `.dump` | S3 |
| Rapport qualité | `data/processed/quality_report.md`, table `quality_results` | S3 |
| Dictionnaire de données | `docs/DATA_DICTIONARY.md` | S3 |
| Protocole de gouvernance (Orange, confidentialité) | `docs/QUALITY_RULES.md` + README « Gouvernance » | S1–S3 |
| Livraison aux membres 2 et 3 | vues `v_zone_overview`, `v_mobilite_journaliere`, `v_osm_par_zone` | fin S3 (jalon J2) |
