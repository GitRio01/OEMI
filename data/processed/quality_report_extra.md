# Rapport — sources complémentaires — run x_abab08332b

Statut : **PARTIAL** · chargé : 611323 · rejeté : 0

| Jeu | Contrôle | Vérifiés | Échecs | Statut | Détails |
|---|---|---:|---:|---|---|
| worldpop | cellules_chargées_2021 | 145221 | 0 | ✅ PASS | fenêtre -4.481,5.199,-3.696,5.625 ; population totale de la fenêtre = 6,686,803 |
| overture_places | lieux_valides:overture_places_pilot.parquet | 16145 | 0 | ✅ PASS |  |
| overture_places | part_catégorie_non_reconnue | 16145 | 14179 | ✅ PASS | 14179/16145 lieux en « autre » : ajuster CATEGORY_RULES si besoin (information) |
| overture_buildings | bâtiments_valides:overture_buildings_pilot.parquet | 446137 | 0 | ✅ PASS |  |
| gtfs | arrêts_valides:gtfs_abidjan.zip | 3820 | 0 | ✅ PASS | 398 lignes ; n_lignes par arrêt calculé |
| antennes | fichier_fourni | 0 | 0 | ⚠️ WARNING | Non fournie : D4D (accès sur demande, voir docs) et/ou OpenCelliD (data/raw/opencellid/, MCC 612) — facultatif |
| indicateurs_externes | fichier_fourni | 0 | 0 | ⚠️ WARNING | Non fournie (facultatif) : modèle dans data/templates/indicateurs_externes.csv |
| population_grille | coordonnées_dans_Côte_d'Ivoire | 145221 | 0 | ✅ PASS |  |
| batiments_overture | coordonnées_dans_Côte_d'Ivoire | 446137 | 0 | ✅ PASS |  |
| lieux_overture | coordonnées_dans_Côte_d'Ivoire | 16145 | 0 | ✅ PASS |  |
| arrets_transport | coordonnées_dans_Côte_d'Ivoire | 3820 | 0 | ✅ PASS |  |
| batiments_overture | part_rattachée_à_une_zone | 446137 | 226043 | ✅ PASS | 220094/446137 rattachés (les autres sont hors des polygones de zones chargés — information) |
| lieux_overture | part_rattachée_à_une_zone | 16145 | 4375 | ✅ PASS | 11770/16145 rattachés (les autres sont hors des polygones de zones chargés — information) |
| arrets_transport | part_rattachée_à_une_zone | 3820 | 2335 | ✅ PASS | 1485/3820 rattachés (les autres sont hors des polygones de zones chargés — information) |
| worldpop | ratio_vs_RGPH:CI-ABJ-ANYAMA:2021 | 1 | 1 | ⚠️ WARNING | WorldPop 519563 vs RGPH 2021 389592 (ratio 1.33) ; seuil indicatif 0,7–1,3 ; écart normal : méthodes et dates différentes |
| worldpop | ratio_vs_RGPH:CI-ABJ-BINGERVILLE:2021 | 1 | 0 | ✅ PASS | WorldPop 203439 vs RGPH 2021 204656 (ratio 0.99) ; seuil indicatif 0,7–1,3 ; écart normal : méthodes et dates différentes |
| worldpop | ratio_vs_RGPH:CI-ABJ-COCODY:2021 | 1 | 1 | ⚠️ WARNING | WorldPop 1262719 vs RGPH 2021 692583 (ratio 1.82) ; seuil indicatif 0,7–1,3 ; écart normal : méthodes et dates différentes |
| worldpop | ratio_vs_RGPH:CI-ABJ-MARCORY:2021 | 1 | 1 | ⚠️ WARNING | WorldPop 315365 vs RGPH 2021 214061 (ratio 1.47) ; seuil indicatif 0,7–1,3 ; écart normal : méthodes et dates différentes |
| worldpop | ratio_vs_RGPH:CI-ABJ-PLATEAU:2021 | 1 | 0 | ✅ PASS | WorldPop 7163 vs RGPH 2021 7186 (ratio 1.00) ; seuil indicatif 0,7–1,3 ; écart normal : méthodes et dates différentes |
| worldpop | ratio_vs_RGPH:CI-ABJ-SONGON:2021 | 1 | 1 | ⚠️ WARNING | WorldPop 307922 vs RGPH 2021 89778 (ratio 3.43) ; seuil indicatif 0,7–1,3 ; écart normal : méthodes et dates différentes |
| osm_vs_overture | supermarchés_OSM_retrouvés_dans_Overture_150m | 413 | 0 | ✅ PASS | 90/413 (22 %) — mesure de fiabilité/complétude d'OSM (information, à commenter dans le rapport) |