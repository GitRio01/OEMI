# Rapport de fusion des nouveaux fichiers

- Généré le : 2026-11-07T16:19:42.588938+00:00
- Mode : **apply**
- Règle de sécurité : Comptages d'insertion observés dans PostgreSQL; les clés déjà présentes ont été ignorées.
- Aucun `UPDATE`, `DELETE` ou remplacement de ligne n'est exécuté.

## Analyse des tables existantes

| Table | Clé primaire / unicité | Contraintes et usage retenus |
|---|---|---|
| `source_catalog` | `source_id`; `source_code` UNIQUE | Sources traçables; `access_status` limité à ACTIVE, BLOCKED ou PLANNED; pas de remplacement des métadonnées.
| `zones_geographiques` | `zone_id`; `zone_code` UNIQUE | Niveaux limités à COMMUNE, SOUS_PREFECTURE, DISTRICT; pas de création automatique de régions.
| `population_territoriale` | `population_id`; UNIQUE (`zone_code`,`year_ref`) | Population entière non négative, liée à une zone connue.
| `lieux_osm` | (`osm_id`,`osm_type`) | Catégories existantes: commerce_alimentaire, marche, pharmacie, banque, sante, education, transport, voirie_principale, voirie_autre, commerce_autre, service_autre, autre.
| `equipements_publics` | `asset_id`; UNIQUE (`external_id`,`asset_type`,`source_id`) | Équipements géolocalisés; le portail fourni est un inventaire de jeux, pas un inventaire d'équipements.
| `enquetes_terrain` | `observation_id`; `observation_code` UNIQUE | Observations de terrain; aucune enquête déduite des fichiers.
| `mobilite_agregee` | `mobility_id`; UNIQUE (`zone_code`,`period_start`,`period_end`,`data_status`) | Valeurs non négatives; statuts OBSERVED_AGGREGATED ou SYNTHETIC.
| `population_grille` | `grid_id` | Population modélisée WorldPop, sans clé naturelle persistante par cellule.
| `batiments_overture` / `lieux_overture` | `building_id` / `place_id`; `overture_id` UNIQUE | Tables spécifiques à Overture, non réutilisées pour OSM GPKG.
| `lignes_transport` / `arrets_transport` | (`feed_code`,`route_id`) / UNIQUE (`feed_code`,`stop_id`) | Structures GTFS, distinctes de statistiques agrégées.
| `antennes_reseau` | `antenna_pk`; UNIQUE (`source_id`,`external_id`) | Antennes par source; aucune source correspondante dans les nouveaux CSV.
| `indicateurs_externes` | `indicator_pk`; UNIQUE (`source_name`,`indicator`,`commune`,`year_ref`) | URL et année obligatoires, granularité commune; insuffisant pour les séries régionales/nationales et catégories multidimensionnelles livrées.
| `etl_runs` / `quality_results` | `run_id` / `quality_id` | États de run et qualité limités par CHECK; le nouveau chargement ne réécrit pas les rapports historiques.

Les catégories OSM ne sont pas une classification universelle de tous les secteurs. Les nouveaux domaines sont conservés dans le canal extensible `observations_complementaires` sans modifier les catégories ou CHECK existants.
Il n'existe pas de référentiel global de secteurs dans le schéma principal: `source_type` et les domaines sont textuels; les seuls domaines fermés incluent `zone_level`, `access_status` et `data_status`. `lieux_osm.category` est NOT NULL mais sans CHECK SQL; les valeurs existantes sont contrôlées par `osm_category()`.

Extension additive proposée: `observations_complementaires.record_key` est la clé primaire stable; `source_id` référence `source_catalog`; `domain`, `category`, `subcategory` restent ouverts; les champs `raw_json` et `dimensions_json` conservent les valeurs source et les détails de classification.

## Résultat par fichier

- Fichiers inventoriés : 28.
- Lignes CSV (incluant les vues filtrées) : 2,171.
- Doublons dans le lot CSV : 245; lignes XLSX miroir : 24.
- Lignes source rejetées : 14.
- Observations tabulaires insérées : 1,806; fiches catalogue insérées : 211.
- Détail des rejets : `data\rejected\merge_new_data_rejected_20261107T161942589506Z.csv`.
- PDF : 54 observations insérées selon `data/processed/pdf_merge_report.md`.
- GeoPackage : 76,813 entités insérées selon `data/processed/geofabrik_merge_report.md`.

| Fichier | Lignes / entités | Doublons | Rejets | Nouvelles lignes | Table cible | Transformation / statut |
|---|---:|---:|---:|---:|---|---|
| `Accidents-du-travail.csv` | 208 | 0 | 11 | 197 | `observations_complementaires` | Année + catégorie et sous-catégorie conservées comme dimensions; valeur en nombre d'accidents.; rejets: nombre d'accidents absent ou non numérique: 11 (chargement appliqué (ON CONFLICT DO NOTHING)) |
| `Analyses_Thematiques_Tome2_Migration.pdf` | 9 | 0 | 0 | 9 | `observations_complementaires (chargeur PDF)` | Extraction manuelle vérifiée; année, unité, période, géographie, page/table et note de portée conservées en dimensions/raw_json. Voir pdf_merge_report.md. (chargement appliqué (ON CONFLICT DO NOTHING)) |
| `Cahier_des_charges_Orange_EcoMobility_Intelligence_Professionnel.pdf` | N/A | N/A | 0 | 0 | `source_catalog (référence à valider)` | Document PDF; lignes de données non dénombrables sans extraction et vérification humaine. (documenté, non chargé) |
| `Chiffres_Cles_CIV_2025.pdf` | 11 | 0 | 0 | 11 | `observations_complementaires (chargeur PDF)` | Extraction manuelle vérifiée; année, unité, période, géographie, page/table et note de portée conservées en dimensions/raw_json. Voir pdf_merge_report.md. (chargement appliqué (ON CONFLICT DO NOTHING)) |
| `Evolution du Budget de l'Etat de Côte d'Ivoire entre 2000 et 2023 (milliard).csv` | 24 | 0 | 0 | 24 | `observations_complementaires` | Année tirée de INDICATEUR; valeur budgétaire conservée en milliards, devise à confirmer. (chargement appliqué (ON CONFLICT DO NOTHING)) |
| `Evolution du Budget de l'Etat de Côte d'Ivoire entre 2000 et 2023 (milliard).xlsx` | 24 | 24 | 0 | 0 | `observations_complementaires` | Copie Excel de Evolution du Budget de l'Etat de Côte d'Ivoire entre 2000 et 2023 (milliard).csv; lignes déjà représentées par le CSV, non chargée. (miroir du CSV) |
| `Evolution_Nombre_Abonnes_1960_2023.csv` | 19 | 0 | 0 | 29 | `observations_complementaires` | Une observation par année et série (total / PEPT); cellules vides ignorées. (chargement appliqué (ON CONFLICT DO NOTHING)) |
| `Fréquentations des musées et institutions assimilées.csv` | 72 | 0 | 0 | 72 | `observations_complementaires` | Année, établissement, catégorie et détail conservés; effectif utilisé comme valeur. (chargement appliqué (ON CONFLICT DO NOTHING)) |
| `ivory-coast-261103.osm.pbf` | N/A | N/A | 0 | 0 | `lieux_osm (après extraction et normalisation)` | PBF binaire; comptage exact nécessite osmium/pyrosm. Source nationale, ne pas charger sans filtre spatial. (documenté, non chargé) |
| `ivory-coast-261103-free.gpkg\ivory-coast.gpkg` | 1836752 | 6431 | 0 | 76813 | `osm_geofabrik_features` | Filtrage exact sur Abidjan, dédoublonnage contre les tables centrales, géométries conservées dans la table dédiée. Voir geofabrik_merge_report.md. (chargement appliqué (ON CONFLICT DO NOTHING)) |
| `les_transports_en_chiffres_1er_semestre_2024_version_finale.pdf` | 24 | 0 | 0 | 24 | `observations_complementaires (chargeur PDF)` | Extraction manuelle vérifiée; année, unité, période, géographie, page/table et note de portée conservées en dimensions/raw_json. Voir pdf_merge_report.md. (chargement appliqué (ON CONFLICT DO NOTHING)) |
| `les_transports_en_chiffres_2023_1.pdf` | 10 | 0 | 0 | 10 | `observations_complementaires (chargeur PDF)` | Extraction manuelle vérifiée; année, unité, période, géographie, page/table et note de portée conservées en dimensions/raw_json. Voir pdf_merge_report.md. (chargement appliqué (ON CONFLICT DO NOTHING)) |
| `map.osm` | 483 | 0 | 0 | 0 | `lieux_osm (points) / zones_geographiques (limites); lignes sans cible` | XML OSM; node: 404, way: 79. Non chargé: faire une extraction locale par zone et appliquer osm_category(). (documenté, non chargé) |
| `metadata_regions_20261104203030.csv` | 33 | 0 | 0 | 99 | `observations_complementaires` | Population, superficie et densité éclatées en indicateurs; année de référence absente donc NULL. (chargement appliqué (ON CONFLICT DO NOTHING)) |
| `planification-electrification-rurale-proner.csv` | 16 | 0 | 0 | 32 | `observations_complementaires` | Année + nombre de localités et taux de couverture; les unités sont explicites. (chargement appliqué (ON CONFLICT DO NOTHING)) |
| `Portail officiel des données ouvertes.csv` | 213 | 0 | 2 | 211 | `source_catalog` | Catalogue de jeux; dédoublonnage par Identifiant global entre le fichier complet et ses vues filtrées; licence laissée à vérifier.; rejets: ligne(s) CSV mal form?e(s): 2 (candidats catalogue) |
| `Portail officiel des données ouvertes_commerce.csv` | 4 | 4 | 0 | 0 | `source_catalog` | Catalogue de jeux; dédoublonnage par Identifiant global entre le fichier complet et ses vues filtrées; licence laissée à vérifier. (candidats catalogue) |
| `Portail officiel des données ouvertes_commune.csv` | 7 | 7 | 0 | 0 | `source_catalog` | Catalogue de jeux; dédoublonnage par Identifiant global entre le fichier complet et ses vues filtrées; licence laissée à vérifier. (candidats catalogue) |
| `Portail officiel des données ouvertes_filtré.csv` | 183 | 183 | 1 | 0 | `source_catalog` | Catalogue de jeux; dédoublonnage par Identifiant global entre le fichier complet et ses vues filtrées; licence laissée à vérifier.; rejets: ligne(s) CSV mal form?e(s): 1 (candidats catalogue) |
| `Portail officiel des données ouvertes_marché.csv` | 12 | 12 | 0 | 0 | `source_catalog` | Catalogue de jeux; dédoublonnage par Identifiant global entre le fichier complet et ses vues filtrées; licence laissée à vérifier. (candidats catalogue) |
| `Portail officiel des données ouvertes_recensement.csv` | 15 | 15 | 0 | 0 | `source_catalog` | Catalogue de jeux; dédoublonnage par Identifiant global entre le fichier complet et ses vues filtrées; licence laissée à vérifier. (candidats catalogue) |
| `Portail officiel des données ouvertes_santé.csv` | 24 | 24 | 0 | 0 | `source_catalog` | Catalogue de jeux; dédoublonnage par Identifiant global entre le fichier complet et ses vues filtrées; licence laissée à vérifier. (candidats catalogue) |
| `Psgouv 2023- juin 2024 final.csv` | 1337 | 0 | 0 | 1337 | `observations_complementaires` | Désignation utilisée comme indicateur; district/région, initiative et catégorie préservés. (chargement appliqué (ON CONFLICT DO NOTHING)) |
| `ivory-coast-261103-free.gpkg\README` | N/A | N/A | 0 | 0 | `Aucun chargement automatique` | Fichier de référence; validation/import spécifique requis. (documenté, non chargé) |
| `RGPH2021-RESULTATS-GLOBAUX-VF.pdf` | N/A | N/A | 0 | 0 | `source_catalog (référence à valider)` | Document PDF; lignes de données non dénombrables sans extraction et vérification humaine. (documenté, non chargé) |
| `Répartition des localités selon le type (Urbain Rural) - RGPH 2021.csv` | 4 | 0 | 0 | 16 | `observations_complementaires` | Chaque ligne est éclatée en indicateurs de nombre, pourcentage, population et moyenne. (chargement appliqué (ON CONFLICT DO NOTHING)) |
| `SMI_CIV-Round 1 Report_.pdf` | N/A | N/A | 0 | 0 | `source_catalog (référence à valider)` | Document PDF; lignes de données non dénombrables sans extraction et vérification humaine. (documenté, non chargé) |
| `SSATP_UTM_FinalReport_COTEDIVOIRE - FINAL EDIT.pdf` | N/A | N/A | 0 | 0 | `source_catalog (référence à valider)` | Document PDF; lignes de données non dénombrables sans extraction et vérification humaine. (documenté, non chargé) |

## Classification proposée pour les nouvelles séries

| Domaine additionnel (non imposé aux tables existantes) | Sources |
|---|---|
| `SOCIAL_SANTE_TRAVAIL` | Accidents du travail |
| `ECONOMIE_FINANCES` | Budget de l'État |
| `TELECOMMUNICATIONS` | Nombre d'abonnés et PEPT |
| `CULTURE_TOURISME` | Fréquentation des musées |
| `DEMOGRAPHIE_TERRITOIRE` | Population, superficie et densité régionales |
| `ENERGIE` | Électrification rurale |
| `PROGRAMMES_PUBLICS` | Résultats PSGouv |
| `DEMOGRAPHIE` | Répartition urbain/rural du RGPH 2021 |

Ces valeurs sont des domaines descriptifs ouverts, pas une migration des catégories OSM. Les lignes brutes et dimensions d'origine restent en JSON pour audit.

## Contrôles et limites

- Les fichiers de portail sont dédoublonnés par `Identifiant` sur l'ensemble du lot; les fichiers filtrés ne rechargent pas leurs jeux déjà présents.
- Le classeur budget est traité comme miroir du CSV si ses lignes correspondent; le CSV est la source canonique.
- `metadata_regions_*.csv` ne contient pas d'année de référence: `year_ref` reste NULL; la date dans le nom du fichier n'est pas assimilée à une année statistique.
- La période PSGouv est conservée comme dimension (2023–juin 2024); les données ne sont pas injectées dans RGPH ni dans la population communale.
- La population « ABIDJAN » de la table régionale ressemble au total RGPH déjà calculé pour le district; elle reste une mesure externe séparée, sans remplacement, et sa méthode/période doit être vérifiée.
- Les identifiants/classes des sources, leur licence et les valeurs budgétaires/devise doivent être confirmés avant usage analytique ou commercial.
- Les PDF retenus sont extraits par `src/load_pdf_supplements.py`; le GeoPackage est filtré par `src/load_geofabrik_abidjan.py` et chargé dans `osm_geofabrik_features`. Le PBF national et le XML OSM ne sont pas chargés; leurs traitements spécifiques restent à définir.
- Les anciens rapports `quality_report.md` et `quality_report_extra.md` décrivent le contenu chargé avant cette fusion; ils ne sont pas réécrits par cette commande.

## Rejouabilité

1. Exécuter `python src\merge_new_data.py` pour recalculer l'analyse sans toucher à PostgreSQL.
2. Vérifier les lignes de ce rapport et les réserves de licence/période.
3. Exécuter `python src\merge_new_data.py --apply` pour appliquer le schéma additif et insérer les nouvelles clés.
4. Rejouer `--apply` est sûr: `source_code` et `record_key` sont uniques et tous les conflits utilisent `DO NOTHING`.
