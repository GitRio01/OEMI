# Rapport d'exécution ETL — run 164c2be3df23

Statut : **PARTIAL** · chargé : 9124 · rejeté : 0

| Jeu | Contrôle | Vérifiés | Échecs | Statut | Détails |
|---|---|---:|---:|---|---|
| anstat_rgph | unites_attendues_14 | 14 | 0 | ✅ PASS |  |
| anstat_rgph | hommes+femmes=total (tolérance 2) | 14 | 0 | ✅ PASS |  |
| anstat_rgph | hommes+femmes=total exact | 14 | 4 | ⚠️ WARNING | Écarts de 1 unité dans le tableau officiel : CI-ABJ-ADJAME, CI-ABJ-COCODY, CI-ABJ-PORT-BOUET, CI-ABJ-ANYAMA |
| anstat_rgph | rapport_masculinite_recalcule (±1) | 14 | 0 | ✅ PASS | Confirme l'ordre des colonnes (1re = femmes, 2e = hommes) |
| anstat_rgph | taille_moyenne<=population/ménages | 14 | 0 | ✅ PASS |  |
| anstat_rgph | somme population_total = Total-Ville (10 communes) | 10 | 1 | ⚠️ WARNING | somme=5616634 publié=5616633 écart=1 |
| anstat_rgph | somme households = Total-Ville (10 communes) | 10 | 0 | ✅ PASS | somme=1261750 publié=1261750 écart=0 |
| anstat_rgph | somme population_total = Total sous-préfectures | 4 | 1 | ⚠️ WARNING | somme=704383 publié=704384 écart=-1 |
| anstat_rgph | somme households = Total sous-préfectures | 4 | 0 | ✅ PASS | somme=152386 publié=152386 écart=0 |
| anstat_rgph | somme population_total = District (14 unités) | 14 | 0 | ✅ PASS | somme=6321017 publié=6321017 écart=0 |
| anstat_rgph | somme households = District (14 unités) | 14 | 0 | ✅ PASS | somme=1414136 publié=1414136 écart=0 |
| anstat_rgph | fraîcheur (millésime 2021) | 1 | 1 | ⚠️ WARNING | Recensement 2021 : population à date de dénombrement (14/12/2021) ; à actualiser par projection si l'ANStat publie des estimations plus récentes. Ne pas présenter comme population actuelle. |
| geoboundaries | zones_rapprochées_par_nom | 14 | 11 | ⚠️ WARNING | 3/14 zones avec géométrie ; rapprochement par nom normalisé ; les autres sont complétées par la limite OSM si l'extraction OSM a été faite. |
| osm:CI-ABJ-COCODY | coordonnées_valides | 5286 | 0 | ✅ PASS |  |
| osm:CI-ABJ-COCODY | doublons_osm_id | 5286 | 0 | ✅ PASS |  |
| osm:CI-ABJ-COCODY | taux_objets_sans_nom | 5286 | 426 | ✅ PASS | Complétude de l'attribut name (information, pas rejet) |
| osm:CI-ABJ-MARCORY | coordonnées_valides | 1146 | 0 | ✅ PASS |  |
| osm:CI-ABJ-MARCORY | doublons_osm_id | 1146 | 0 | ✅ PASS |  |
| osm:CI-ABJ-MARCORY | taux_objets_sans_nom | 1146 | 123 | ✅ PASS | Complétude de l'attribut name (information, pas rejet) |
| osm:CI-ABJ-PLATEAU | coordonnées_valides | 648 | 0 | ✅ PASS |  |
| osm:CI-ABJ-PLATEAU | doublons_osm_id | 648 | 0 | ✅ PASS |  |
| osm:CI-ABJ-PLATEAU | taux_objets_sans_nom | 648 | 80 | ✅ PASS | Complétude de l'attribut name (information, pas rejet) |
| public_assets | fichier_fourni | 0 | 0 | ⚠️ WARNING | Non fournie : normaliser un jeu validé de data.gouv.ci vers data/templates/public_assets.csv |
| field_surveys | fichier_fourni | 0 | 0 | ⚠️ WARNING | Non fournie : enquêtes terrain à réaliser (protocole docs/FIELD_SURVEY_PROTOCOL.md) |
| orange_agg | fichier_fourni | 0 | 0 | ⚠️ WARNING | Non fournie (orange_aggregated.csv) |
| syn_mob | zone_connue_periode_valeur | 2016 | 0 | ✅ PASS | statut chargé : SYNTHETIC |
| postgis | zones_avec_géométrie | 14 | 8 | ⚠️ WARNING | 6/14 zones ont une géométrie (geoBoundaries ou limite OSM) |
| postgis | géométries_valides_ST_IsValid | 6 | 0 | ✅ PASS |  |
| postgis | SRID=4326 | 6 | 0 | ✅ PASS |  |
| postgis | objets_OSM_dans_leur_zone | 7074 | 34 | ⚠️ WARNING | Objets dont le point n'est pas dans le polygone de la zone (ex. centre d'une voie qui déborde) |