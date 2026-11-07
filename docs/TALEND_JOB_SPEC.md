# Spécification des jobs Talend (Talend Open Studio for Data Integration)

⚠ Ce document est un **plan de construction**, pas un export natif Talend (`.item`) : aucun projet Talend n'a pu être
généré/validé dans l'environnement de développement. Les jobs sont conçus pour reproduire **exactement** les règles de
`src/load_all.py` (implémentation de référence en Python ; l'intégration Talend et le run PostgreSQL doivent être validés localement).

## Contexte (Repository > Contexts > `OEMI`)

| Variable | Valeur par défaut | Usage |
|---|---|---|
| `db_host`, `db_port`, `db_name`, `db_user`, `db_pass` | 127.0.0.1, 5432, oemi, postgres, mot_de_passe | `tPostgresqlConnection` (mot de passe en contexte chiffré, jamais dans Git) |
| `root_dir` | chemin du dépôt | dossiers `data/raw`, `data/processed`, `data/rejected` |
| `pilot_communes` | Cocody,Marcory,Plateau | filtre `is_pilot` |
| `orange_authorized` | false | garde-fou JOB_05 (`tDie` si fichier présent et false) |
| `run_id` | `TalendDate.getDate("yyyyMMddHHmmss")` | traçabilité `etl_runs` |

## Job maître `JOB_OEMI_MASTER`

`tPrejob` (INSERT `etl_runs` statut RUNNING) → `tPostgresqlConnection` → `tRunJob` en série : JOB_00 → JOB_01 → … → JOB_99 →
`tPostgresqlCommit` → `tPostjob` (UPDATE `etl_runs` SUCCESS/PARTIAL/FAILED). `tLogCatcher` + `tDie` sur erreur → `tPostgresqlRollback`.
Les extractions réseau (OSM, portails) sont lancées par `tSystem` appelant `python src/extract_osm.py` / `harvest_open_portals.py`
(Talend ne gère pas bien Nominatim/Overpass avec reprises) ; Talend charge ensuite les fichiers bruts.

## Sous-jobs

* **JOB_00_ZONES** : `tFileInputDelimited` (`data/reference/zones_abidjan.csv`, UTF-8, séparateur `,`) → `tMap` (`is_pilot` = `StringHandling.UPCASE(commune)` ∈ `pilot_communes`) → `tPostgresqlOutput` `zones_geographiques` (action *Insert or update*, clé `zone_code`).
* **JOB_01_ANSTAT** : `tFileInputDelimited` (`data/processed/anstat_rgph2021_abidjan.csv`) → `tSchemaComplianceCheck` (entiers ≥ 0) → `tMap` (rejets : population_male+population_female ≠ total de plus de 2 → sortie *reject*) → `tPostgresqlOutput` `population_territoriale` (clé `zone_code, year_ref`). Génération du CSV : `tSystem` → `python src/extract_anstat.py` (l'analyse du PDF à milliers espacés est faite en Python avec contraintes ; ne pas la refaire en `tExtractRegexFields`).
* **JOB_02_OSM** : `tFileList` (`osm_CI-ABJ-*.json`, dernier fichier par zone) → `tFileInputJSON` (loop `$.elements[*]`) → `tMap` (lat = `lat` sinon `center.lat` ; `category` via routine `OsmCategory.categorize(tags)` portant les règles de `osm_category()` ; `zone_code` extrait du nom de fichier) → `tFilterRow` (−90≤lat≤90, −180≤lon≤180 ; rejets → `tFileOutputDelimited` `data/rejected/osm_*`) → `tUniqRow` (osm_id, osm_type) → `tPostgresqlOutput` `lieux_osm`.
* **JOB_03_PUBLIC** : `tFileInputDelimited` (`public_assets.csv`) → contrôle colonnes obligatoires → `tUniqRow` (external_id, asset_type) → `tPostgresqlOutput` `equipements_publics`.
* **JOB_04_SURVEY** : `tFileInputDelimited` → `tJavaRow` refuse les colonnes contenant nom/téléphone/email/CNI → validation date/commune/type → `tPostgresqlOutput` `enquetes_terrain`.
* **JOB_05_ORANGE** : `tFileExist` → si présent et `orange_authorized`=false → `tDie` + ligne `quality_results` FAIL ; sinon contrôles zone connue/période/valeur ≥ 0 → `tPostgresqlOutput` `mobilite_agregee` (`data_status`='OBSERVED_AGGREGATED').
* **JOB_06_SYNTHETIC** : `tFileInputDelimited` (`data/synthetic/mobility_synthetic.csv`) → mêmes contrôles → `data_status`='SYNTHETIC'.
* **JOB_99_QUALITY** : requêtes d'agrégation → `quality_results` ; `tFileOutputDelimited` du rapport ; mise à jour de `etl_runs`.

## Schémas Talend à créer (Repository > Metadata > DB Connections > PostgreSQL)

Importer les tables de `sql/01_schema_postgresql.sql` (Retrieve Schema) ; types dates en `Date` (`yyyy-MM-dd HH:mm:ss`), `DECIMAL(10,7)` → `BigDecimal`.

## Règles transverses

Ne jamais écraser `data/raw` ; rejets exportés avec raison ; encodage UTF-8 ; secrets en contexte ; commits/exports Talend versionnés
dans `talend/` (dossier réservé). Critère d'acceptation : à données identiques, les comptages Talend = comptages du run Python (`etl_runs`).


## Paramètres PostgreSQL/PostGIS
- Port par défaut : `5432`.
- Base : `oemi`, schéma : `public`.
- Extension PostGIS : exécuter `CREATE EXTENSION IF NOT EXISTS postgis;` avant l'import des métadonnées.
- Les champs `geom` sont de type `geometry(...,4326)` ; les colonnes géométriques nécessitent le support PostGIS côté Talend/JDBC.
- Pilote JDBC : PostgreSQL (org.postgresql.Driver). Ne pas utiliser de composant ou driver MySQL.
