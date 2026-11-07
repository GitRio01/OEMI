-- Vues d'exploitation des sources complémentaires (pour les membres 2 et 3). Rejouables.
DROP VIEW IF EXISTS v_qualite_globale;
DROP VIEW IF EXISTS v_zone_features;
DROP VIEW IF EXISTS v_supermarches_contexte;
DROP VIEW IF EXISTS v_concordance_osm_overture;
DROP VIEW IF EXISTS v_transport_par_zone;
DROP VIEW IF EXISTS v_antennes_par_zone;
DROP VIEW IF EXISTS v_batiments_par_zone;
DROP VIEW IF EXISTS v_population_grille_zone;

-- Population WorldPop (grille 100 m) agrégée par zone et comparée au RGPH 2021 (ratio ≈ 1 attendu, écart normal : méthodes et dates différentes)
CREATE VIEW v_population_grille_zone AS
SELECT z.zone_code, z.zone_name, g.year_ref, p.population_total AS pop_rgph_2021,
       ROUND(SUM(g.pop)) AS pop_worldpop,
       ROUND((SUM(g.pop) / NULLIF(p.population_total, 0))::numeric, 2) AS ratio_worldpop_rgph
FROM zones_geographiques z
JOIN population_territoriale p ON p.zone_code = z.zone_code
JOIN population_grille g ON z.geom IS NOT NULL AND ST_Within(g.geom, z.geom)
GROUP BY z.zone_id, p.population_id, g.year_ref;

CREATE VIEW v_batiments_par_zone AS
SELECT zone_code, COUNT(*) AS n_batiments, ROUND(SUM(area_m2)) AS emprise_totale_m2,
       ROUND(AVG(area_m2), 1) AS emprise_moyenne_m2,
       COUNT(*) FILTER (WHERE source_dataset ILIKE '%google%') AS n_source_google,
       COUNT(*) FILTER (WHERE source_dataset ILIKE '%openstreetmap%') AS n_source_osm
FROM batiments_overture WHERE zone_code IS NOT NULL GROUP BY zone_code;

CREATE VIEW v_antennes_par_zone AS
SELECT a.zone_code, s.source_code, COUNT(*) AS n_antennes
FROM antennes_reseau a JOIN source_catalog s ON s.source_id = a.source_id
WHERE a.zone_code IS NOT NULL GROUP BY a.zone_code, s.source_code;

CREATE VIEW v_transport_par_zone AS
SELECT zone_code, COUNT(*) AS n_arrets, SUM(n_lignes) AS somme_lignes_par_arret
FROM arrets_transport WHERE zone_code IS NOT NULL GROUP BY zone_code;

-- Fiabilité d'OSM : part des supermarchés OSM retrouvés dans Overture à moins de 150 m (et inversement)
CREATE VIEW v_concordance_osm_overture AS
SELECT o.zone_code, o.osm_id, o.name AS nom_osm,
       EXISTS (SELECT 1 FROM lieux_overture p
               WHERE p.category = 'commerce_alimentaire'
                 AND ST_DWithin(ST_Transform(o.geom, 32630), p.geom_utm, 150)) AS retrouve_dans_overture
FROM lieux_osm o WHERE o.category = 'commerce_alimentaire' AND o.geom IS NOT NULL;

-- Une ligne par supermarché OSM avec son contexte (entrées de l'IPET : bassin de population, accessibilité, bâti, concurrence)
CREATE VIEW v_supermarches_contexte AS
SELECT o.osm_id, o.name, o.zone_code, o.latitude, o.longitude,
       ROUND(COALESCE(pop.p1, 0)) AS pop_1km, ROUND(COALESCE(pop.p2, 0)) AS pop_2km,
       COALESCE(st.n, 0) AS arrets_500m,
       COALESCE(bt.n, 0) AS batiments_500m,
       COALESCE(cc.n, 0) AS autres_supermarches_1km
FROM lieux_osm o
CROSS JOIN LATERAL (SELECT ST_Transform(o.geom, 32630) AS u) pt
LEFT JOIN LATERAL (SELECT SUM(g.pop) FILTER (WHERE ST_DWithin(g.geom_utm, pt.u, 1000)) AS p1,
                          SUM(g.pop) AS p2
                   FROM population_grille g WHERE ST_DWithin(g.geom_utm, pt.u, 2000)) pop ON TRUE
LEFT JOIN LATERAL (SELECT COUNT(*) AS n FROM arrets_transport a WHERE ST_DWithin(a.geom_utm, pt.u, 500)) st ON TRUE
LEFT JOIN LATERAL (SELECT COUNT(*) AS n FROM batiments_overture b WHERE ST_DWithin(b.geom_utm, pt.u, 500)) bt ON TRUE
LEFT JOIN LATERAL (SELECT COUNT(*) AS n FROM lieux_osm x
                   WHERE x.shop = 'supermarket' AND x.osm_id <> o.osm_id
                     AND ST_DWithin(ST_Transform(x.geom, 32630), pt.u, 1000)) cc ON TRUE
WHERE o.shop = 'supermarket' AND o.geom IS NOT NULL;

-- Tableau unique par zone pour l'IPET (membre 3) : toutes les sources, avec leur statut de disponibilité (NULL = source non chargée)
CREATE VIEW v_zone_features AS
SELECT z.zone_code, z.zone_name, z.is_pilot,
       p.population_total AS pop_rgph_2021, p.households,
       ROUND((ST_Area(z.geom::geography) / 1000000.0)::numeric, 2) AS area_km2,
       wp.pop_worldpop, wp.ratio_worldpop_rgph,
       sm.n_supermarches_osm, sm.n_commerce_alimentaire_osm,
       ovp.n_commerce_alimentaire_overture,
       tr.n_arrets, bt.n_batiments, bt.emprise_totale_m2,
       an.n_antennes
FROM zones_geographiques z
LEFT JOIN population_territoriale p ON p.zone_code = z.zone_code
LEFT JOIN (SELECT zone_code, MAX(pop_worldpop) AS pop_worldpop, MAX(ratio_worldpop_rgph) AS ratio_worldpop_rgph
           FROM v_population_grille_zone GROUP BY zone_code) wp ON wp.zone_code = z.zone_code
LEFT JOIN (SELECT zone_code, COUNT(*) FILTER (WHERE shop = 'supermarket') AS n_supermarches_osm,
                  COUNT(*) FILTER (WHERE category = 'commerce_alimentaire') AS n_commerce_alimentaire_osm
           FROM lieux_osm GROUP BY zone_code) sm ON sm.zone_code = z.zone_code
LEFT JOIN (SELECT zone_code, COUNT(*) FILTER (WHERE category = 'commerce_alimentaire') AS n_commerce_alimentaire_overture
           FROM lieux_overture GROUP BY zone_code) ovp ON ovp.zone_code = z.zone_code
LEFT JOIN v_transport_par_zone tr ON tr.zone_code = z.zone_code
LEFT JOIN v_batiments_par_zone bt ON bt.zone_code = z.zone_code
LEFT JOIN (SELECT zone_code, SUM(n_antennes) AS n_antennes FROM v_antennes_par_zone GROUP BY zone_code) an ON an.zone_code = z.zone_code;

-- Contrôles qualité du dernier run PRINCIPAL + du dernier run « sources complémentaires » (préfixe x_), côte à côte
CREATE VIEW v_qualite_globale AS
SELECT q.run_id, q.dataset_name, q.check_name, q.records_checked, q.records_failed, q.status, q.details
FROM quality_results q
WHERE q.run_id IN (
  (SELECT run_id FROM etl_runs WHERE run_id NOT LIKE 'x\_%' ORDER BY started_at DESC LIMIT 1),
  (SELECT run_id FROM etl_runs WHERE run_id LIKE 'x\_%' ORDER BY started_at DESC LIMIT 1));
