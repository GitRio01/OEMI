# Règles de qualité et résultats observés

| Code | Règle | Application | Résultat sur les données réelles chargées |
|---|---|---|---|
| QR-ANSTAT-01 | 14 unités attendues pour le district d'Abidjan | `load_anstat` | PASS |
| QR-ANSTAT-02 | hommes + femmes = total (tolérance 2) ; exact signalé | idem | PASS (tolérance) ; **WARNING exact : écart de 1 pour Adjamé, Cocody, Port-Bouët, Anyama** (arrondi présent dans le tableau officiel) |
| QR-ANSTAT-03 | rapport de masculinité recalculé = publié (±1) | idem | PASS ; confirme que la 1re colonne extraite = femmes, la 2e = hommes |
| QR-ANSTAT-04 | taille moyenne ≤ population/ménages (+0,06) | idem | PASS |
| QR-ANSTAT-05 | sommes des communes/sous-préfectures/district = totaux publiés | idem | ménages exacts ; **population : écart de ±1** sur Total-Ville (5 616 634 calculé vs 5 616 633 publié) et sur les sous-préfectures ; district exact |
| QR-ANSTAT-06 | fraîcheur | idem | WARNING permanent : millésime 2021 |
| QR-OSM-01 | coordonnées WGS84 valides | `load_osm` | à l'exécution |
| QR-OSM-02 | doublons (osm_id, type) | idem | à l'exécution |
| QR-MOB-01 | zone connue, période cohérente (fin > début), valeur ≥ 0 | `load_mobility` | PASS sur le synthétique |
| QR-ORG-01 | Orange chargé seulement si `ORANGE_DATA_AUTHORIZED=true` | `load_mobility` | testé (bloqué par défaut) |
| QR-ENQ-01 | colonnes potentiellement personnelles refusées | `load_surveys` | testé |

Statuts : **PASS** ; **WARNING** (écart toléré, information ou famille non fournie) ; **FAIL** (blocage : ex. Orange non autorisé).
Le statut global d'un run est PARTIAL dès qu'un WARNING existe — normal tant que OSM, data.gouv.ci, enquêtes et Orange ne sont pas fournis.
Un rejet est exporté dans `data/rejected/<jeu>_rejected_<run_id>.csv`, jamais supprimé silencieusement.

## Contrôles PostGIS (ajoutés en v3)
| Code | Règle | Statut attendu |
|---|---|---|
| QR-GEO-01 | toutes les zones ont une géométrie | WARNING tant que ni geoBoundaries ni OSM n'ont été chargés |
| QR-GEO-02 | `ST_IsValid(geom)` vrai pour toutes les zones | PASS |
| QR-GEO-03 | SRID = 4326 | PASS |
| QR-GEO-04 | chaque objet OSM est dans le polygone de sa zone (`ST_Intersects`) | PASS, ou WARNING si le centre d'une voie déborde |
