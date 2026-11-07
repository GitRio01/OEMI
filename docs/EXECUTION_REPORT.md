# Rapport d'exécution — version PostgreSQL/PostGIS (v3.1)

## 1. Défauts trouvés dans l'archive reçue et corrigés
| # | Défaut | Conséquence | Correction |
|---|---|---|---|
| 1 | `is_pilot` (BOOLEAN) alimenté avec un entier | **le chargement s'arrêtait dès la 1re zone** (psycopg 3 est strict sur les types) ; c'est la cause des 4 tests en échec laissés dans `.pytest_cache` | valeur booléenne Python |
| 2 | Paramètres `NULL` dans des expressions `CASE … ST_GeomFromText(NULLIF(:x,''))` | erreur PostgreSQL « could not determine data type of parameter » dès qu'un équipement ou une enquête n'avait pas de géométrie | géométrie calculée en Python, passée avec `CAST(… AS text)` |
| 3 | `NaN` pandas envoyés à PostgreSQL | stockés comme `'NaN'` dans les colonnes NUMERIC (valeurs aberrantes silencieuses) | nettoyage NaN/NA/NaT → `NULL` |
| 4 | Une erreur dans une famille de sources annulait toute la transaction | un CSV défectueux bloquait tout le chargement | un `SAVEPOINT` par famille : l'erreur est tracée en `FAIL`, le reste est chargé |
| 5 | La base `oemi` devait être créée à la main ; erreurs de connexion brutes | blocage fréquent des débutants | création automatique + messages d'aide (mot de passe, service arrêté, PostGIS absent) |
| 6 | Pas de géométrie des zones sans accès à geoBoundaries | colonnes `geom` vides, surface/densité impossibles | limite polygonale OSM (Nominatim) capturée à l'extraction et chargée en repli (`geom_source`) |
| 7 | Aucun contrôle PostGIS | géométries invalides non détectées | `ST_IsValid`, SRID 4326, objets OSM dans leur zone ; géométries rendues valides par `ST_MakeValid` |
| 8 | Vue `v_zone_overview` sans surface ni densité ; dépendait d'un `GROUP BY` fragile | indicateurs spatiaux absents pour le membre 3 | `area_km2`, `densite_hab_km2` (PostGIS `geography`), regroupement par clé primaire |
| 9 | Les tests écrivaient dans `data/rejected/` ; documentation avec antislashs doublés (`.venv\\Scripts`) | dépôt pollué, commandes Windows fausses | tests isolés (dossier temporaire) ; guide réécrit |
| 10 | `quality_report.*` et fichiers de rejet hérités d'un run MariaDB | rapport trompeur | régénérés par un run PostgreSQL |

## 2. Ce qui a été exécuté et vérifié (PostgreSQL 16.15 + PostGIS 3.4, environnement Linux de développement)
* **18 tests réussis** (dont 7 ajoutés : PostGIS, SRID, NaN, WKT invalide, isolation d'erreurs, repli limite OSM, messages d'erreur).
* Run complet sur base vierge : création automatique de la base, 2 044 lignes chargées, 0 rejet ; relance **idempotente**.
* Données réelles chargées : ANStat/RGPH 2021, district d'Abidjan, **6 321 017 habitants**, 14 unités ; mobilité synthétique étiquetée (2 016 lignes).
* Toutes les requêtes SQL du guide exécutées sans erreur.
* Message d'aide vérifié pour un mauvais mot de passe.
* Vérification complémentaire de la fusion des nouveaux fichiers (7 novembre 2026) :
  1 806 observations tabulaires, 211 fiches catalogue, 54 observations issues de 4 PDF et 76 813 entités OSM
  ont été ajoutées aux tables complémentaires dédiées; 14 lignes mal renseignées/mal formées ont été rejetées
  avec leur motif et le classeur budget miroir a été dédoublonné (24 lignes).
  Les clés déjà présentes dans `lieux_osm` (6 414 correspondances) ont été écartées; `lieux_osm` (7 074),
  `zones_geographiques` (14), `population_territoriale` (14) et `mobilite_agregee` (2 016) n'ont pas changé.
  Toutes les 76 813 géométries importées sont valides et en SRID 4326. Détails : `data/processed/pdf_merge_report.md`
  et `data/processed/geofabrik_merge_report.md`.

## 3. Ce qui n'a PAS pu être vérifié ici (à faire sur votre poste)
| Élément | Raison | Action |
|---|---|---|
| Installation Windows (EDB, Stack Builder, PowerShell) | environnement Linux ici | suivre le guide ; en cas de blocage, copier le message d'erreur |
| Collectes réseau OSM, geoBoundaries, inventaire data.gouv.ci | aucun nouveau téléchargement réseau dans cette vérification; les données OSM GeoPackage fournies localement ont toutefois été filtrées et chargées dans `osm_geofabrik_features` | étape 8 et étape 8 quater du guide |
| API de data.gouv.ci | jamais vérifiée (le script teste udata puis CKAN) | inventaire manuel si le CSV est vide |
| Talend | pas d'export natif `.item` ; disponibilité de l'outil à confirmer | étape 10 du guide |
| Données Orange, enquêtes de terrain | non fournies | voir guide, étape 9 |

## 4. Constats sur les données RGPH réelles (inchangés)
Colonne « HOMMES » du PDF = femmes (vérifié par le rapport de masculinité) ; écarts de ±1 dans le tableau officiel ;
taille moyenne de ménage calculée sur les ménages ordinaires ; Plateau = 7 186 résidents (fréquentation ≠ population résidente).

## 5. Points à trancher (annexe C)
Communes pilotes (par défaut Cocody, Marcory, Plateau) ; « ENSTAT » interprété comme **ANStat** ; conditions de réutilisation ANStat et licences data.gouv.ci.

## 6. Réserves sur les sources ajoutées
* Le GeoPackage est sous ODbL 1.0; attribution © contributeurs OpenStreetMap requise. La table dédiée ne change pas
  les vues calculées depuis `lieux_osm`.
* Les licences de réutilisation des statistiques PDF et des jeux du portail restent à vérifier avant redistribution.
* Le rapport PDF inclut des séries agrégées nationales/district-wide; elles ne constituent pas des flux par commune.
