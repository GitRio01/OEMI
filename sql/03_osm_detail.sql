-- Exploitation des tags OSM (texte et liens) : colonnes utiles extraites de tags_json (JSON stocké en TEXT)
DROP VIEW IF EXISTS v_concurrence_supermarche;
DROP VIEW IF EXISTS v_osm_qualite_tags;
DROP VIEW IF EXISTS v_osm_detail;

CREATE VIEW v_osm_detail AS
SELECT o.osm_id, o.osm_type, o.zone_code, o.category, o.name, o.amenity, o.shop, o.highway,
       o.latitude, o.longitude, o.geom,
       t.j ->> 'brand'            AS brand,
       t.j ->> 'operator'         AS operator,
       t.j ->> 'opening_hours'    AS opening_hours,
       t.j ->> 'addr:street'      AS addr_street,
       t.j ->> 'addr:suburb'      AS addr_suburb,
       t.j ->> 'cuisine'          AS cuisine,
       COALESCE(t.j ->> 'website', t.j ->> 'contact:website') AS website,
       t.j ->> 'wikidata'         AS wikidata,
       t.j ->> 'building'         AS building,
       t.j ->> 'level'            AS level,
       (t.j ? 'name')             AS has_name,
       (t.j ? 'opening_hours')    AS has_opening_hours,
       (t.j ? 'website' OR t.j ? 'contact:website') AS has_website
FROM lieux_osm o
CROSS JOIN LATERAL (SELECT o.tags_json::jsonb AS j) t;

-- Complétude des attributs par catégorie (alimente le rapport qualité)
CREATE VIEW v_osm_qualite_tags AS
SELECT zone_code, category, COUNT(*) AS n,
       ROUND(100.0 * COUNT(*) FILTER (WHERE has_name) / COUNT(*), 1) AS pct_nom,
       ROUND(100.0 * COUNT(*) FILTER (WHERE has_opening_hours) / COUNT(*), 1) AS pct_horaires,
       ROUND(100.0 * COUNT(*) FILTER (WHERE has_website) / COUNT(*), 1) AS pct_site_web
FROM v_osm_detail
GROUP BY zone_code, category;

-- Cas d'usage « supermarché » (CDC §2.3) : concurrence et bassin de population par zone (indicateur de présélection, pas de rentabilité)
CREATE VIEW v_concurrence_supermarche AS
SELECT z.zone_code, z.zone_name, z.is_pilot, p.population_total,
       COUNT(d.osm_id) FILTER (WHERE d.shop = 'supermarket') AS n_supermarches,
       COUNT(d.osm_id) FILTER (WHERE d.shop IN ('convenience','general','greengrocer')) AS n_commerces_proximite,
       COUNT(d.osm_id) FILTER (WHERE d.amenity = 'marketplace') AS n_marches,
       ROUND(p.population_total::numeric / NULLIF(COUNT(d.osm_id) FILTER (WHERE d.shop = 'supermarket'), 0), 0) AS hab_par_supermarche
FROM zones_geographiques z
LEFT JOIN population_territoriale p ON p.zone_code = z.zone_code
LEFT JOIN v_osm_detail d ON d.zone_code = z.zone_code
GROUP BY z.zone_id, p.population_id;
