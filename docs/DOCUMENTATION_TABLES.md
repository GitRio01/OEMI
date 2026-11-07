# Documentation des tables PostgreSQL/PostGIS OEMI

Ce document décrit les **18 tables applicatives** définies par les scripts SQL du projet ainsi
que la table système PostGIS `spatial_ref_sys` présente dans la base : leur rôle,
leurs colonnes, leurs clés et leurs contraintes importantes. Il complète le
[dictionnaire de données](./DATA_DICTIONARY.md), qui résume les notions métier et les vues.

Les scripts `CREATE TABLE IF NOT EXISTS` ne signifient pas que chaque table contient déjà des
lignes. Certaines tables sont optionnelles et restent vides tant que leur source n'est pas
fournie. Les vues ne sont pas des tables et sont répertoriées séparément à la fin.

## 1. Tables principales

Définies dans [`sql/01_schema_postgresql.sql`](../sql/01_schema_postgresql.sql).

### `source_catalog` — provenance et gouvernance des sources

Une ligne décrit un jeu de données ou un fichier source.

- **Clé primaire :** `source_id` (identifiant généré).
- **Clé unique :** `source_code`.
- **Colonnes :** `source_id`, `source_code`, `source_name`, `producer`, `source_type`,
  `license_or_terms`, `source_url`, `collected_at`, `dataset_version`, `geographic_level`,
  `reference_period`, `file_sha256`, `access_status`, `notes`.
- **Contrainte :** `access_status` vaut `ACTIVE`, `BLOCKED` ou `PLANNED`.
- **Relations :** référencée par les tables qui conservent une provenance (`source_id`).
- **À retenir :** la licence, l'empreinte, la période et le producteur permettent d'auditer et
  de qualifier la réutilisation d'une source.

### `zones_geographiques` — référentiel territorial du projet

Une ligne correspond à une unité administrative ou à une zone retenue par le pipeline.

- **Clé primaire :** `zone_id`.
- **Clé unique :** `zone_code` (codes projet, par exemple `CI-ABJ-COCODY`).
- **Colonnes :** `zone_id`, `zone_code`, `zone_name`, `zone_level`, `commune`, `departement`,
  `district`, `is_pilot`, `latitude`, `longitude`, `geom_wkt`, `geom`, `geom_source`, `source_id`.
- **Contraintes :** `zone_level` vaut `COMMUNE`, `SOUS_PREFECTURE` ou `DISTRICT`.
- **Relations :** `source_id` référence `source_catalog`; `zone_code` est référencé par les
  tables territorialisées qui déclarent cette clé étrangère.
- **Géométrie :** `geom` est une géométrie PostGIS en SRID 4326; `geom_wkt` est conservé pour
  échange et audit. Les index servent les recherches attributaires et spatiales.

### `population_territoriale` — population recensée ou territorialisée

- **Clé primaire :** `population_id`.
- **Clé naturelle unique :** (`zone_code`, `year_ref`), une observation par zone et année.
- **Colonnes :** `population_id`, `zone_code`, `year_ref`, `population_total`, `population_male`,
  `population_female`, `masculinity_ratio`, `households`, `avg_household_size`,
  `demographic_json`, `source_id`, `dataset_version`, `loaded_at`.
- **Contraintes :** `zone_code` référence `zones_geographiques`; `population_total` est positif
  ou nul.
- **Usage actuel :** la population RGPH 2021 est la valeur recensée à la date du recensement,
  et ne doit pas être présentée comme une estimation actuelle.

### `lieux_osm` — objets OSM ponctuels utilisés par le pipeline principal

- **Clé primaire composite :** (`osm_id`, `osm_type`).
- **Colonnes :** `osm_id`, `osm_type`, `name`, `category`, `amenity`, `shop`, `highway`,
  `latitude`, `longitude`, `zone_code`, `query_place`, `tags_json`, `geom`, `source_id`,
  `collected_at`.
- **Contraintes :** `category`, `osm_type`, latitude et longitude sont obligatoires. Il n'y a
  pas de contrainte SQL `CHECK` fermant les catégories; la classification est effectuée par
  `osm_category()` dans le pipeline.
- **Géométrie :** `geom` est un point en SRID 4326.
- **Usage :** source des comptages OSM des vues historiques (`v_zone_overview`,
  `v_osm_par_zone`). L'import GeoPackage dédié ne modifie pas cette table.

### `equipements_publics` — équipements issus de sources publiques ou locales

- **Clé primaire :** `asset_id`.
- **Unicité :** (`external_id`, `asset_type`, `source_id`).
- **Colonnes :** `asset_id`, `external_id`, `asset_type`, `asset_name`, `commune`, `zone_code`,
  `latitude`, `longitude`, `address_text`, `geom_wkt`, `geom`, `attributes_json`, `source_id`,
  `collected_at`.
- **Relations :** `source_id` référence `source_catalog`.
- **Géométrie :** géométrie générique SRID 4326; les colonnes attributaires et le WKT préservent
  les informations d'origine.
- **État :** table cible, pas un inventaire automatiquement rempli par le catalogue de jeux
  data.gouv.ci.

### `enquetes_terrain` — observations collectées selon un protocole

- **Clé primaire :** `observation_id`.
- **Clé unique :** `observation_code`.
- **Colonnes :** `observation_id`, `observation_code`, `observed_at`, `commune`, `zone_code`,
  `observation_type`, `observation_value`, `unit`, `latitude`, `longitude`, `protocol_version`,
  `notes`, `source_id`, `geom`.
- **Relations :** `source_id` référence `source_catalog`.
- **Géométrie :** point SRID 4326.
- **Gouvernance :** ne pas y enregistrer de données personnelles; les observations doivent
  préciser leur protocole et leur provenance.

### `mobilite_agregee` — mobilité par zone et période

- **Clé primaire :** `mobility_id`.
- **Unicité :** (`zone_code`, `period_start`, `period_end`, `data_status`).
- **Colonnes :** `mobility_id`, `zone_code`, `period_start`, `period_end`,
  `visitors_estimate`, `data_status`, `source_id`, `dataset_version`, `loaded_at`.
- **Relations :** `zone_code` référence `zones_geographiques`; `source_id` référence
  `source_catalog`.
- **Contraintes :** valeur non négative; `period_end > period_start`; `data_status` vaut
  `OBSERVED_AGGREGATED` ou `SYNTHETIC`.
- **Interprétation :** toujours filtrer ou afficher `data_status`. Les lignes `SYNTHETIC` ne sont
  pas des mesures de flux réels.

### `etl_runs` — journal des exécutions du pipeline principal

- **Clé primaire :** `run_id`.
- **Colonnes :** `run_id`, `started_at`, `finished_at`, `status`, `extracted_count`,
  `loaded_count`, `rejected_count`, `message`.
- **Contrainte :** `status` vaut `RUNNING`, `SUCCESS`, `PARTIAL` ou `FAILED`.
- **Relations :** parent des résultats de contrôle dans `quality_results`.

### `quality_results` — contrôles et résultats qualité

- **Clé primaire :** `quality_id`.
- **Colonnes :** `quality_id`, `run_id`, `dataset_name`, `check_name`, `records_checked`,
  `records_failed`, `status`, `details`, `checked_at`.
- **Relations :** `run_id` référence `etl_runs`.
- **Contraintes :** `status` vaut `PASS`, `WARNING` ou `FAIL`.
- **Usage :** les résultats sont historiques et rattachés au run qui les a produits.

## 2. Tables des sources complémentaires

Définies dans [`sql/04_sources_complementaires.sql`](../sql/04_sources_complementaires.sql).
Les colonnes spatiales projetées en UTM sont en SRID 32630 (mesures métriques pour Abidjan);
les géométries d'échange sont en SRID 4326.

### `population_grille` — population modélisée sur grille

- **Clé primaire :** `grid_id`.
- **Colonnes :** `grid_id`, `source_id`, `year_ref`, `pop`, `geom`, `geom_utm`.
- **Relations :** `source_id` référence `source_catalog`.
- **Géométrie :** points de grille en SRID 4326 et projection métrique SRID 32630.
- **Usage :** estimation modélisée, différente du recensement RGPH; agrégée par zone dans
  `v_population_grille_zone`.

### `batiments_overture` — objets bâtis Overture

- **Clé primaire :** `building_id`.
- **Clé unique :** `overture_id`.
- **Colonnes :** `building_id`, `overture_id`, `class`, `subtype`, `height`, `area_m2`,
  `source_dataset`, `zone_code`, `geom`, `geom_utm`, `source_id`, `collected_at`.
- **Relations :** `zone_code` référence `zones_geographiques`; `source_id` référence
  `source_catalog`.
- **Géométrie :** point représentatif en SRID 4326 et géométrie projetée de calcul en SRID 32630.
- **Usage :** agrégats par zone et contexte des commerces dans les vues complémentaires.

### `lieux_overture` — lieux classifiés Overture

- **Clé primaire :** `place_id`.
- **Clé unique :** `overture_id`.
- **Colonnes :** `place_id`, `overture_id`, `name`, `category_raw`, `category`, `confidence`,
  `brand`, `website`, `address_text`, `zone_code`, `geom`, `geom_utm`, `source_id`,
  `collected_at`.
- **Relations :** `zone_code` référence `zones_geographiques`; `source_id` référence
  `source_catalog`.
- **Géométrie :** SRID 4326 et géométrie projetée SRID 32630.
- **Usage :** comparaison avec les lieux OSM dans `v_concordance_osm_overture`.

### `lignes_transport` — lignes d'un flux de transport (GTFS)

- **Clé primaire composite :** (`feed_code`, `route_id`).
- **Colonnes :** `feed_code`, `route_id`, `route_short_name`, `route_long_name`, `route_type`,
  `source_id`.
- **Relations :** `source_id` référence `source_catalog`.
- **Usage :** référentiel des lignes importées d'un flux; distinct des mesures agrégées de
  `mobilite_agregee`.

### `arrets_transport` — arrêts d'un flux de transport

- **Clé primaire :** `stop_pk`.
- **Clé unique :** (`feed_code`, `stop_id`).
- **Colonnes :** `stop_pk`, `feed_code`, `stop_id`, `stop_name`, `n_lignes`, `zone_code`, `geom`,
  `geom_utm`, `source_id`.
- **Relations :** `zone_code` référence `zones_geographiques`; `source_id` référence
  `source_catalog`.
- **Géométrie :** point SRID 4326 et projection métrique SRID 32630.

### `antennes_reseau` — localisation d'antennes cellulaires

- **Clé primaire :** `antenna_pk`.
- **Clé unique :** (`source_id`, `external_id`).
- **Colonnes :** `antenna_pk`, `source_id`, `external_id`, `radio`, `mcc`, `net`, `range_m`,
  `reference_period`, `zone_code`, `geom`, `geom_utm`.
- **Relations :** `source_id` est obligatoire et référence `source_catalog`; `zone_code` référence
  `zones_geographiques`.
- **Géométrie :** point SRID 4326 et projection métrique SRID 32630.
- **Usage :** source complémentaire facultative; une antenne n'est pas une observation individuelle
  de mobilité.

### `indicateurs_externes` — indicateurs ajoutés manuellement

- **Clé primaire :** `indicator_pk`.
- **Unicité :** (`source_name`, `indicator`, `commune`, `year_ref`).
- **Colonnes :** `indicator_pk`, `source_name`, `source_url`, `indicator`, `zone_code`, `commune`,
  `year_ref`, `value`, `unit`, `notes`, `loaded_at`.
- **Relations :** `zone_code` référence `zones_geographiques`.
- **Contraintes :** source, URL, indicateur, année, valeur et date de chargement sont obligatoires.
- **Limite :** cette table impose une granularité communale/annuelle; les observations plus
  diverses vont dans `observations_complementaires`.

## 3. Tables d'extensions additives

### `observations_complementaires` — séries statistiques multi-domaines

Définie dans [`sql/06_merge_new_data.sql`](../sql/06_merge_new_data.sql) pour conserver les
indicateurs CSV/PDF sans les faire entrer artificiellement dans les tables RGPH, mobilité ou
équipements.

- **Clé primaire :** `record_key` (SHA-256 stable).
- **Colonnes :** `record_key`, `source_id`, `dataset_code`, `data_domain`, `indicator`,
  `category`, `subcategory`, `geography_level`, `geography_name`, `year_ref`, `value`, `unit`,
  `dimensions_json`, `raw_json`, `loaded_at`.
- **Relations :** `source_id` référence `source_catalog`.
- **Contraintes :** source, code de jeu, domaine, indicateur et date de chargement obligatoires.
  Les catégories et domaines sont textuels et extensibles; les deux champs JSON sont non nuls.
- **Idempotence :** les chargeurs utilisent `ON CONFLICT DO NOTHING`; une clé déjà existante
  n'est pas remplacée.
- **Provenance :** `dimensions_json` décrit période, géographie et dimensions métier;
  `raw_json` préserve les champs source.

### `osm_geofabrik_features` — entités OSM spatiales du GeoPackage

Définie dans [`sql/07_osm_geofabrik_features.sql`](../sql/07_osm_geofabrik_features.sql).
Elle conserve les géométries et attributs de lignes, lieux et POI du GeoPackage dans une table
dédiée, sans modifier `lieux_osm`.

- **Clé primaire :** `feature_key` (SHA-256 de la source et de l'identifiant OSM).
- **Colonnes :** `feature_key`, `source_id`, `layer_name`, `source_layers`, `osm_id`, `osm_type`,
  `fclass`, `category`, `name`, `attributes_json`, `geom`, `collected_at`.
- **Relations :** `source_id` référence `source_catalog`.
- **Géométrie :** type générique PostGIS SRID 4326; index spatial GiST.
- **Dédoublonnage :** les objets déjà présents dans `lieux_osm` sous la paire (`osm_type`,
  `osm_id`) sont écartés. `feature_key` empêche le rechargement du même extrait.
- **Classification :** `category` peut être NULL si la classe d'origine n'a pas de correspondance
  OEMI sûre; `fclass` et `attributes_json` conservent la valeur source.
- **Portée :** filtrée sur Abidjan; cette table n'alimente pas automatiquement les vues
  historiques fondées sur `lieux_osm`. Licence source : ODbL 1.0, attribution © contributeurs
  OpenStreetMap.

## 4. Table système PostGIS

### `spatial_ref_sys` — référentiel des systèmes de coordonnées

Cette table est créée et maintenue par l'extension PostGIS, et non par les scripts métier OEMI.
Elle contient les définitions de systèmes de référence spatiale (SRID) utilisées par les colonnes
géométriques. La base du projet utilise notamment le SRID 4326 pour le stockage géographique et
le SRID 32630 pour les calculs métriques à Abidjan. Ne pas modifier directement les lignes de
cette table.

## 5. Vues de lecture (non des tables)

Les vues sont recréées par les scripts SQL et ne stockent pas indépendamment leurs résultats.

| Vue | Contenu |
|---|---|
| `v_zone_overview` | Population RGPH, surface/densité si géométrie disponible et comptages `lieux_osm` par catégorie. |
| `v_osm_par_zone` | Nombre d'objets OSM par zone et catégorie. |
| `v_mobilite_journaliere` | Somme des estimations de mobilité par jour, zone et statut (observé/synthétique). |
| `v_derniere_execution_qualite` | Contrôles qualité du dernier run principal. |
| `v_population_grille_zone` | Population WorldPop agrégée à la zone et comparée au RGPH. |
| `v_batiments_par_zone` | Comptages et emprises des bâtiments Overture par zone. |
| `v_antennes_par_zone` | Antennes par zone et par source. |
| `v_transport_par_zone` | Comptage d'arrêts et nombre de lignes associés par zone. |
| `v_concordance_osm_overture` | Indique si un lieu alimentaire OSM a un correspondant Overture à proximité. |
| `v_supermarches_contexte` | Contexte spatial des supermarchés OSM (population, arrêts, bâtiments, concurrence). |
| `v_zone_features` | Synthèse par zone des sources RGPH, WorldPop, OSM, Overture, transport et antennes. |
| `v_qualite_globale` | Contrôles qualité du dernier run principal et du dernier run de sources complémentaires. |

## 6. Vérifier les tables présentes dans votre base

Dans pgAdmin / Query Tool, cette requête affiche les tables et vues du schéma `public` réellement
créées dans la base courante :

```sql
SELECT table_type, table_name
FROM information_schema.tables
WHERE table_schema = 'public'
  AND table_type IN ('BASE TABLE', 'VIEW')
ORDER BY table_type, table_name;
```

Les scripts de création sont idempotents. Pour la liste exacte des colonnes et types présents
dans votre version de la base :

```sql
SELECT table_name, ordinal_position, column_name, data_type,
       character_maximum_length, is_nullable
FROM information_schema.columns
WHERE table_schema = 'public'
ORDER BY table_name, ordinal_position;
```
