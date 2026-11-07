# Dictionnaire de données (schéma PostgreSQL/PostGIS v3)

Pour la description détaillée de toutes les tables, clés, contraintes, relations et géométries, voir
[`DOCUMENTATION_TABLES.md`](./DOCUMENTATION_TABLES.md).

Clé commune : `zone_code` = `CI-ABJ-<NOM-EN-MAJUSCULES>` (ex. `CI-ABJ-COCODY`). Codes **définis par le projet**
(l'ANStat ne publie pas de code ici) : ils restent stables tant que le référentiel `data/reference/zones_abidjan.csv` ne change pas.

| Table | Clé | Champs principaux | Notes |
|---|---|---|---|
| source_catalog | source_code | producer, license_or_terms, source_url, dataset_version, reference_period, file_sha256, access_status | `access_status` : ACTIVE / BLOCKED (Orange) / PLANNED |
| zones_geographiques | zone_code | zone_name, zone_level (COMMUNE / SOUS_PREFECTURE), commune, departement, district, is_pilot, latitude, longitude, geom_wkt, geom (Geometry, SRID 4326) | 14 unités du district d'Abidjan ; `is_pilot` selon `PILOT_COMMUNES` ; géométrie vide tant que les limites ne sont pas chargées |
| population_territoriale | (zone_code, year_ref) | population_total, population_male, population_female, masculinity_ratio, households, avg_household_size, demographic_json | RGPH 2021 ; population recensée au 14/12/2021 ; FK vers zones |
| lieux_osm | (osm_id, osm_type) | name, category, amenity, shop, highway, latitude, longitude, zone_code, tags_json, geom (Point, SRID 4326) | `category` : commerce_alimentaire, marche, pharmacie, banque, sante, education, transport, voirie_principale, voirie_autre, commerce_autre, service_autre |
| equipements_publics | (external_id, asset_type, source_id) | asset_name, commune, zone_code, coordonnées, geom_wkt, geom (Geometry, SRID 4326), attributes_json | data.gouv.ci / collectivités |
| enquetes_terrain | observation_code | observed_at, commune, zone_code, observation_type, observation_value, unit, protocol_version | Aucune donnée personnelle |
| mobilite_agregee | (zone_code, period_start, period_end, data_status) | visitors_estimate, data_status (OBSERVED_AGGREGATED / SYNTHETIC) | CHECK valeur ≥ 0 et fin > début |
| etl_runs | run_id | status, extracted/loaded/rejected_count | Historique d'exécution |
| quality_results | quality_id | run_id, dataset_name, check_name, records_checked, records_failed, status, details | Résultats des contrôles |
| observations_complementaires | record_key | source_id, dataset_code, data_domain, indicator, category, subcategory, geography, year_ref, value, unit, dimensions_json, raw_json | Séries externes nationales/régionales et catégorisées; clé SHA-256 stable; insertion additive |
| osm_geofabrik_features | feature_key | source_id, layer_name, source_layers, osm_id, osm_type, fclass, category, name, attributes_json, geom (Geometry, SRID 4326), collected_at | Extraction Geofabrik OSM filtrée sur Abidjan; clé SHA-256; géométrie et attributs source conservés; séparée de `lieux_osm` et des vues historiques |

Vues : `v_zone_overview` (population + comptages OSM par catégorie, pour l'IPET), `v_osm_par_zone`,
`v_mobilite_journaliere`, `v_derniere_execution_qualite`.

## Extension additive — observations complémentaires

`observations_complementaires` stocke les sources de la racine qui ne correspondent pas aux clés ni aux niveaux géographiques
des tables déjà chargées. `source_id` référence `source_catalog`; `record_key` est une clé stable construite à partir du fichier,
de ses dimensions et de la valeur d'origine. Une contrainte de clé primaire et `ON CONFLICT DO NOTHING` rendent le chargement
rejouable sans modification d'une ligne existante.

Les nouveaux `domain`, `category` et `subcategory` sont des libellés ouverts. Les domaines proposés sont
`SOCIAL_SANTE_TRAVAIL`, `ECONOMIE_FINANCES`, `TELECOMMUNICATIONS`, `CULTURE_TOURISME`,
`DEMOGRAPHIE_TERRITOIRE`, `ENERGIE`, `PROGRAMMES_PUBLICS` et `DEMOGRAPHIE`. Ils ne modifient pas les catégories OSM,
les niveaux de `zones_geographiques` ni les contrôles de mobilité. `dimensions_json` conserve les dimensions métier
(ex. musée, catégorie de visiteurs, région, initiative); `raw_json` garde les colonnes d'origine. `year_ref` est NULL si
la source ne fournit pas explicitement une année de référence.

## Extension spatiale — GeoPackage Geofabrik

`osm_geofabrik_features` conserve les entités pertinentes du GeoPackage dans une table dédiée afin de ne pas convertir
des lignes/polygones en points ni de modifier les catégories ou clés de `lieux_osm`. Le filtrage est effectué avec
l'intersection PostGIS de la limite du district autonome d'Abidjan; les clés `(osm_type, osm_id)` déjà présentes dans
`lieux_osm` sont ignorées et `feature_key` rend le chargement rejouable. Les valeurs `category` restent NULL lorsque la
classe source ne se mappe pas sûrement à `osm_category()`; `fclass` et `attributes_json` conservent les attributs bruts.
Cette table n'alimente pas automatiquement `v_zone_overview` ou les autres vues fondées sur `lieux_osm`.

## Définitions RGPH utilisées

* `population_total` : population résidente recensée au 14/12/2021 (pas une estimation actuelle).
* `masculinity_ratio` : hommes pour 100 femmes, tel que publié.
* `households` : nombre de ménages ; `avg_household_size` : taille moyenne **publiée** (ménages ordinaires, donc parfois
  inférieure à population/ménages, ex. Plateau 4,4 publié vs 4,54 calculé).


## Compléments PostgreSQL/PostGIS (v3)
* `zones_geographiques.geom` : `geometry(Geometry,4326)` (limite de la zone, rendue valide par `ST_MakeValid`) ; `geom_wkt` : copie texte pour audit ;
  `geom_source` : `GEOBOUNDARIES` ou `OSM_NOMINATIM`.
* `lieux_osm.geom`, `enquetes_terrain.geom` : `geometry(Point,4326)` ; `equipements_publics.geom` : point ou polygone. Index GiST sur toutes les colonnes `geom`.
* `v_zone_overview` ajoute `area_km2` (surface calculée sur l'ellipsoïde via `geography`) et `densite_hab_km2` (population RGPH 2021 / surface) ;
  ces deux colonnes sont vides tant qu'aucune limite n'est chargée.

## Vues d'exploitation des tags OSM (v3.1)
* `v_osm_detail` : une ligne par objet OSM, avec `brand`, `operator`, `opening_hours`, `addr_street`, `addr_suburb`, `website`, `wikidata`, `building`, `level` et les booléens `has_name`, `has_opening_hours`, `has_website` (extraits de `tags_json::jsonb`).
* `v_osm_qualite_tags` : % d'objets avec nom / horaires / site web, par zone et catégorie.
* `v_concurrence_supermarche` : supermarchés, commerces de proximité, marchés et habitants par supermarché, par zone (présélection, pas de prévision de rentabilité).
