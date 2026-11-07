-- Vues de livraison aux membres 2 (mobilité) et 3 (SIG/IPET). Rejouables : DROP puis CREATE.
DROP VIEW IF EXISTS v_zone_overview;
DROP VIEW IF EXISTS v_osm_par_zone;
DROP VIEW IF EXISTS v_mobilite_journaliere;
DROP VIEW IF EXISTS v_derniere_execution_qualite;

CREATE VIEW v_osm_par_zone AS
SELECT zone_code, category, COUNT(*) AS n_objets
FROM lieux_osm
WHERE zone_code IS NOT NULL
GROUP BY zone_code, category;

-- Une ligne par zone ; surface et densité calculées par PostGIS (geography = surface sur l'ellipsoïde, en km2)
CREATE VIEW v_zone_overview AS
SELECT z.zone_code, z.zone_name, z.zone_level, z.is_pilot,
       p.year_ref, p.population_total, p.households, p.avg_household_size,
       ROUND((ST_Area(z.geom::geography) / 1000000.0)::numeric, 2) AS area_km2,
       ROUND((p.population_total / NULLIF(ST_Area(z.geom::geography) / 1000000.0, 0))::numeric, 0) AS densite_hab_km2,
       COUNT(o.osm_id) FILTER (WHERE o.category = 'commerce_alimentaire') AS n_commerce_alimentaire,
       COUNT(o.osm_id) FILTER (WHERE o.category = 'marche') AS n_marches,
       COUNT(o.osm_id) FILTER (WHERE o.category = 'pharmacie') AS n_pharmacies,
       COUNT(o.osm_id) FILTER (WHERE o.category = 'banque') AS n_banques,
       COUNT(o.osm_id) FILTER (WHERE o.category = 'sante') AS n_sante,
       COUNT(o.osm_id) FILTER (WHERE o.category = 'education') AS n_education,
       COUNT(o.osm_id) FILTER (WHERE o.category = 'transport') AS n_transport,
       COUNT(o.osm_id) FILTER (WHERE o.category = 'voirie_principale') AS n_voirie_principale
FROM zones_geographiques z
LEFT JOIN population_territoriale p ON p.zone_code = z.zone_code
LEFT JOIN lieux_osm o ON o.zone_code = z.zone_code
GROUP BY z.zone_id, p.population_id;

CREATE VIEW v_mobilite_journaliere AS
SELECT zone_code, period_start::date AS jour, data_status,
       SUM(visitors_estimate) AS visitors_estimate, COUNT(*) AS n_periodes
FROM mobilite_agregee
GROUP BY zone_code, period_start::date, data_status;

CREATE VIEW v_derniere_execution_qualite AS
SELECT q.*
FROM quality_results q
JOIN (SELECT run_id FROM etl_runs ORDER BY started_at DESC LIMIT 1) r ON r.run_id = q.run_id;
