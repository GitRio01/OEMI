# Catalogue des sources — Membre 1 (mise à jour v3.2)

Mise en correspondance de l'**annexe B** du cahier des charges et des **sources complémentaires** avec les types de données à collecter.
Colonne « Statut » = état réel : « code testé » signifie testé sur des **données fictives de test** (le téléchargement réel dépend de votre accès Internet) ;
« chargé (réel) » signifie que des données réelles sont dans la base.
Les mentions « à confirmer » signalent une information issue de fiches publiques consultées lors de la recherche, **à re-vérifier sur la page du jeu** avant usage.

## A. Sources citées dans le cahier des charges (annexe B)

| Type de donnée | Source | URL de référence | Granularité | Licence / conditions | Table(s) | Statut |
|---|---|---|---|---|---|---|
| Population, ménages, sexe (RGPH 2021) | **ANStat** (ex-INS) — « RGPH-2021 Résultats globaux », 22/07/2022 | https://plan.gouv.ci/uploads/publications/RGPH2021-RESULTATS-GLOBAUX-VF.pdf (annexe B cite https://www.ins.ci/) | Commune / sous-préfecture, population au 14/12/2021 | Publication officielle ; mention de la source ; réutilisation à confirmer auprès de l'ANStat | `zones_geographiques`, `population_territoriale` | **Chargé (réel)** |
| Données ouvertes nationales : marchés, équipements, limites | Portail national des données ouvertes | https://data.gouv.ci/ | Variable selon jeu | À relever jeu par jeu | `equipements_publics` | API non reconnue (404) → **inventaire manuel** |
| Commerces, services, équipements, routes, arrêts | OpenStreetMap | https://www.openstreetmap.org/copyright | Objet (point/voie) | ODbL — attribution + partage à l'identique | `lieux_osm` | **Chargé (réel)** pour les communes extraites |
| Mobilité / fréquentation agrégée | Orange Côte d'Ivoire (Flux Vision = service de référence, **pas** un accès) | https://www.orange-business.com/ | Zone × période | Autorisation écrite obligatoire | `mobilite_agregee` (`OBSERVED_AGGREGATED`) | **Bloqué** (non accordé) |
| Fréquentation simulée | Générée localement | — | Zone × heure | FICTIF | `mobilite_agregee` (`SYNTHETIC`) | Chargé, étiqueté |
| Validation terrain | Enquêtes OEMI | — | Observation | Protocole + consentement | `enquetes_terrain` | Non réalisée (remplaçable par vérification documentaire `DESK-v1`) |
| Documentation technique (PostGIS, PostgreSQL, Streamlit, scikit-learn, XGBoost, Prophet, QGIS) | — | cf. annexe B | — | — | — | Pas des sources de données |

La **loi n° 2013-450 du 19 juin 2013** est la référence juridique à valider avec les responsables conformité avant tout traitement de données personnelles (aucune n'est collectée ici).

## B. Sources complémentaires intégrées (hors annexe B)

Collecte : `python src/collect_extra.py all` — chargement et contrôles : `python src/load_extra.py` (ou `python src/run_extra.py`).

| Type de donnée | Source | URL de référence | Granularité | Licence / conditions | Table(s) | Alimente | Statut |
|---|---|---|---|---|---|---|---|
| Population en grille (estimation modélisée, 2015-2030) | **WorldPop** — « Constrained individual countries 2015-2030 (100 m) », R2024B | https://hub.worldpop.org/geodata/listing?id=100 | Cellule ≈ 100 m | CC BY 4.0 d'après la fiche WorldPop (**à confirmer**) ; citer WorldPop | `population_grille` | Potentiel démographique (25 %) ; population dans un rayon de 1/2 km | Code testé ; téléchargement auto non garanti (procédure manuelle fournie) |
| Bâtiments (empreintes, dont Google Open Buildings) | **Overture Maps** — thème Buildings (via le paquet Python `overturemaps`) | https://docs.overturemaps.org/ | Bâtiment (centroïde + surface approchée) | Thème sous ODbL d'après l'annonce initiale (**à vérifier pour la release utilisée**) ; attribuer les sources d'origine | `batiments_overture` | Densité de bâti (proxy résidentiel) | Code testé ; collecte à lancer en local |
| Points d'intérêt (commerces, écoles, santé…) | **Overture Maps** — thème Places | https://docs.overturemaps.org/ | Point | Thème Places sous licence permissive d'après l'annonce initiale (**à vérifier**) | `lieux_overture` | Environnement commercial (10 %) ; **recoupement de la complétude d'OSM** | Code testé ; collecte à lancer en local |
| Transport collectif (bus SOTRA/STL/SITRANS, gbakas, woro-woro) | **GTFS Abidjan** — Digital Transport for Africa (jeu relayé par TUMI) | https://hub.tumidata.org/dataset/gtfs | Arrêts, lignes | ⚠ **Creative Commons NON COMMERCIALE** d'après la fiche TUMI → incompatible avec une commercialisation B2B (CDC §14.1) | `arrets_transport`, `lignes_transport` | Accessibilité (20 %) | Code testé ; données de janvier 2024, possiblement obsolètes |
| Positions d'antennes (référence historique Orange CI) | **Orange D4D** (Data for Development), déc. 2011 – avr. 2012 ; Blondel et al., arXiv:1210.0137 | https://arxiv.org/abs/1210.0137 | Antenne (≈ 1 238 sites d'après la littérature) | Conditions du challenge : ne pas redistribuer ; **données de plus de 14 ans** | `antennes_reseau` | Référence méthodologique / sanity check de la couverture | Accès actuel **non vérifié** ; chargeur prêt si vous disposez du fichier |
| Positions d'antennes (communautaire) | **OpenCelliD** (MCC 612 = Côte d'Ivoire) | https://opencellid.org/ | Antenne | CC BY-SA 4.0 d'après le site (**à confirmer**) ; jeton gratuit requis ; positions estimées | `antennes_reseau` | Densité de couverture vs population (intérêt Orange CI) | Chargeur prêt ; fichier à télécharger vous-même |
| Statistiques saisies à la main (taux de pénétration, niveau de vie, etc.) | ARTCI, ANStat (enquêtes ménages), Banque mondiale… | selon la publication | Variable | Selon la source ; **source et URL obligatoires** à chaque ligne | `indicateurs_externes` | Contexte socio-économique | Canal prêt (modèle `data/templates/indicateurs_externes.csv`) ; aucune valeur fournie |
| Limites administratives, population par unité, équipements (inventaire) | **HDX**, energydata.info (Banque mondiale), geoBoundaries | https://data.humdata.org/ ; https://energydata.info/ ; https://www.geoboundaries.org/ | ADM1–ADM3 / variable | Licence indiquée par jeu — **vérifier chaque jeu** | `zones_geographiques.geom`, `equipements_publics` | Géométrie des zones | Inventaire HDX fait ; chargement jeu par jeu après validation |

### Pistes non intégrées (non vérifiées dans cette recherche)
* **AMUGA** (observatoire de la mobilité urbaine du Grand Abidjan) : produit des données de mobilité ; disponibilité publique non vérifiée → **à contacter**.
* **ARTCI** (régulateur des télécoms) : statistiques de marché ; à inventorier à la main (canal `indicateurs_externes`).
* **Relations de transport OSM** (cartographie communautaire « Jungle Bus ») : les arrêts sont déjà dans `lieux_osm` (catégorie `transport`) ; les lignes viennent du GTFS.

## C. Quelle source pour quel critère de l'IPET (CDC §9.3)

| Critère (poids indicatif) | Sources réelles disponibles | Source manquante |
|---|---|---|
| Fréquentation agrégée (30 %) | — (D4D = historique 2011-12 seulement) | **Orange (non accordé)** → `SYNTHETIC` pour tester |
| Potentiel démographique (25 %) | RGPH 2021 (commune) + WorldPop (grille) + bâtiments | — |
| Accessibilité (20 %) | OSM (routes principales, arrêts) + GTFS | — |
| Dynamique de fréquentation (15 %) | WorldPop multi-années (croissance démographique, proxy très indirect) | **Orange (non accordé)** |
| Environnement commerces/services (10 %) | OSM + Overture Places | — |

Vue de livraison au membre 3 : `v_zone_features` (une ligne par zone) et `v_supermarches_contexte` (une ligne par supermarché OSM : population à 1/2 km, arrêts à 500 m, bâtiments à 500 m, concurrents à 1 km).

## D. Réserves à écrire dans le rapport
* WorldPop est une **estimation modélisée** (pas un recensement) : l'écart avec le RGPH est contrôlé (`ratio_worldpop_rgph`) mais attendu.
* Les catégories Overture sont rapprochées de nos catégories par une **règle heuristique** (`CATEGORY_RULES` dans `load_extra.py`) à valider sur vos données.
* Les surfaces de bâtiments sont **approchées** (projection locale, erreur < 1 %).
* Licences : **ne publiez ni ne commercialisez** les couches issues du GTFS (NC) ni de D4D sans autorisation ; ODbL/CC BY-SA imposent attribution et, pour ODbL/SA, partage à l'identique des bases dérivées.
* Orange et enquêtes : non fournis (CDC §13.1) ; la démonstration prouve l'architecture et ne mesure pas de flux réels.

## Libellé de l'organisme
Le brief mentionne « ENSTAT/RGPH ». L'organisme statistique national documenté dans les sources consultées est **l'ANStat** (Agence nationale de la statistique, successeur de l'INS) ; c'est ce nom qui est utilisé partout. Si « ENSTAT » désigne une autre entité, le signaler : seuls les libellés changeraient.

## Métadonnées obligatoires par jeu
Producteur, URL, date de collecte, période de référence, version, niveau géographique, licence, empreinte sha256, limites connues → colonnes de `source_catalog` (renseignées automatiquement par les chargeurs).

## E. Nouveaux fichiers fournis à la racine

L'analyse détaillée des volumes, doublons, lignes retenues/rejetées, tables cibles et transformations est produite dans
`data/processed/merge_report.md` et `data/processed/merge_report.json` par `src/merge_new_data.py`.
Chargement vérifié : 1 806 observations tabulaires et 211 fiches portail ajoutées; 14 lignes rejetées avec leur motif;
les 24 lignes du classeur budget sont un miroir du CSV et ne sont pas rechargées.

| Fichier(s) | Contenu / cible | Règles et réserves |
|---|---|---|
| `Accidents-du-travail.csv` | Séries nationales annuelles → `observations_complementaires` | Catégorie et sous-catégorie conservées; les années ou valeurs manquantes sont rejetées. |
| `Evolution du Budget ... .csv` et `.xlsx` | Budget annuel → `observations_complementaires` | CSV canonique; classeur non rechargé lorsqu'il confirme le même contenu; devise à vérifier. |
| `Evolution_Nombre_Abonnes_1960_2023.csv` | Abonnés totaux et PEPT → `observations_complementaires` | Séries séparées; valeurs PEPT absentes restent absentes. |
| `Fréquentations des musées et institutions assimilées.csv` | Fréquentation par établissement/catégorie → `observations_complementaires` | Détail et effectif d'origine conservés. |
| `metadata_regions_*.csv` | Population, superficie et densité → `observations_complementaires` | Année de référence absente, laissée NULL; pas de conversion en zones communales. |
| `planification-electrification-rurale-proner.csv` | Électrification annuelle → `observations_complementaires` | Nombre et taux restent deux indicateurs distincts. |
| `Psgouv 2023- juin 2024 final.csv` | Résultats par désignation/région → `observations_complementaires` | Région, district, initiative et catégorie sont conservés comme dimensions; période 2023–juin 2024. |
| `Répartition des localités ... RGPH 2021.csv` | Statistiques urbaines/rurales → `observations_complementaires` | Chaque mesure devient une observation; population agrégée, pas de mise à jour du RGPH communal. |
| `Portail officiel des données ouvertes*.csv` | Fiches de jeux → `source_catalog` | Dédoublonnage par identifiant sur l'inventaire complet et ses vues filtrées; licence à vérifier jeu par jeu. |
| `map.osm`, `ivory-coast-261103.osm.pbf` | Sources géographiques OSM | Inventoriés, non chargés; extraction par zone et conversion/dédoublonnage restent nécessaires. |
| `ivory-coast-261103-free.gpkg\ivory-coast.gpkg` | `osm_geofabrik_features` | Filtré par intersection PostGIS avec Abidjan; 76 813 nouvelles entités (lieux, POI, transport et routes), sans modifier `lieux_osm`; voir `data/processed/geofabrik_merge_report.md`. Licence ODbL 1.0, attribution © contributeurs OpenStreetMap. |
| Rapports PDF (RGPH, mobilité, statistiques, études) | `observations_complementaires` ou référence non chargée | 54 observations extraites de quatre PDF; documents de référence, RGPH déjà chargé, enquête hors zone et rapport qualitatif exclus. Détail dans `data/processed/pdf_merge_report.md`; vérifier les licences de réutilisation avant redistribution. |

`observations_complementaires` est une extension additive à catégories ouvertes. Les domaines proposés sont
`SOCIAL_SANTE_TRAVAIL`, `ECONOMIE_FINANCES`, `TELECOMMUNICATIONS`, `CULTURE_TOURISME`,
`DEMOGRAPHIE_TERRITOIRE`, `ENERGIE`, `PROGRAMMES_PUBLICS` et `DEMOGRAPHIE`. Ils n'élargissent pas les catégories
OSM ni les niveaux d'administration existants. Voir l'étape 8 quater de `GUIDE_PAS_A_PAS.md` avant d'appliquer la fusion.
