# Import GeoPackage OSM — district d'Abidjan

- Mode : **apply**
- Fichier source : `ivory-coast-261103-free.gpkg\ivory-coast.gpkg`
- Entités dans tout le GeoPackage : 1,836,752; répétitions d'`osm_id` au sein des couches : 1,130.
- Candidats spatialement filtrés (rectangle) : 85,440.
- Entités intersectant la limite avant dédoublonnage : 83,244; doublons/répétitions parmi les couches retenues : 17.
- Entités distinctes intersectant Abidjan après dédoublonnage : 83,227.
- Doublons déjà en base / rechargements : 6,414.
- Entités réellement insérées : 76,813.
- La table dédiée conserve les géométries PostGIS et classes brutes; `category` n'est renseignée que lorsque le rapprochement avec `osm_category()` est sûr.
- Aucune géométrie des zones existantes n'est modifiée.

| Couche | Candidats bbox | Entités distinctes district | Doublons base | Nouvelles lignes | Table cible |
|---|---:|---:|---:|---:|---|
| `gis_osm_pois_free` | 24,592 | 24,499 | 2,514 | 21,985 | `osm_geofabrik_features` |
| `gis_osm_transport_free` | 6,688 | 6,673 | 2,131 | 4,542 | `osm_geofabrik_features` |
| `gis_osm_places_free` | 249 | 221 | 0 | 221 | `osm_geofabrik_features` |
| `gis_osm_roads_free` | 53,911 | 51,834 | 1,769 | 50,065 | `osm_geofabrik_features` |

## Fichiers et géométries écartés

- Bâtiments : Non importés dans les tables Overture existantes : identifiant OSM et type d'objet ne sont pas directement comparables aux identifiants Overture; cible dédiée à définir si leur usage est confirmé.
- Couches polygonales : Non importés dans lieux_osm : le GeoPackage ne distingue pas de façon fiable way et relation pour les polygones.
- Données nationales hors zone : Exclus par l'intersection PostGIS avec la limite admin_level4 Abidjan du même GeoPackage.

## Rejouabilité et licence

- Aucun UPDATE/DELETE; les objets identifiés dans lieux_osm sont exclus et les rechargements utilisent ON CONFLICT DO NOTHING.
- Attribution requise : © contributeurs OpenStreetMap; licence ODbL 1.0 (README fourni avec le GeoPackage).
- Les routes sont découpées à la limite du district; les points sont conservés si couverts par celle-ci.
