-- Sources complémentaires (WorldPop, Overture Maps, GTFS, antennes, indicateurs externes). Rejouable.
-- SRID 4326 = WGS84 (stockage) ; SRID 32630 = UTM 30N, métrique, couvre Abidjan (distances en mètres, index GiST utilisables).
-- Les vues de 05 sont recréées à chaque exécution : on les supprime d'abord pour pouvoir modifier les types de colonnes.
DROP VIEW IF EXISTS v_qualite_globale;
DROP VIEW IF EXISTS v_zone_features;
DROP VIEW IF EXISTS v_supermarches_contexte;
DROP VIEW IF EXISTS v_concordance_osm_overture;
DROP VIEW IF EXISTS v_transport_par_zone;
DROP VIEW IF EXISTS v_antennes_par_zone;
DROP VIEW IF EXISTS v_batiments_par_zone;
DROP VIEW IF EXISTS v_population_grille_zone;

CREATE TABLE IF NOT EXISTS population_grille (
  grid_id BIGSERIAL PRIMARY KEY,
  source_id BIGINT REFERENCES source_catalog(source_id),
  year_ref SMALLINT NOT NULL,
  pop NUMERIC(14,4) NOT NULL,
  geom geometry(Point,4326) NOT NULL,
  geom_utm geometry(Point,32630)
);
CREATE INDEX IF NOT EXISTS idx_popgrid_geom ON population_grille USING GIST (geom);
CREATE INDEX IF NOT EXISTS idx_popgrid_utm ON population_grille USING GIST (geom_utm);
CREATE INDEX IF NOT EXISTS idx_popgrid_src_year ON population_grille (source_id, year_ref);

CREATE TABLE IF NOT EXISTS batiments_overture (
  building_id BIGSERIAL PRIMARY KEY,
  overture_id VARCHAR(80) UNIQUE NOT NULL,
  class TEXT,
  subtype TEXT,
  height NUMERIC(8,2),
  area_m2 NUMERIC(12,1),
  source_dataset TEXT,
  zone_code VARCHAR(60) REFERENCES zones_geographiques(zone_code),
  geom geometry(Point,4326) NOT NULL,
  geom_utm geometry(Point,32630),
  source_id BIGINT REFERENCES source_catalog(source_id),
  collected_at TIMESTAMP NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_bat_geom ON batiments_overture USING GIST (geom);
CREATE INDEX IF NOT EXISTS idx_bat_utm ON batiments_overture USING GIST (geom_utm);
CREATE INDEX IF NOT EXISTS idx_bat_zone ON batiments_overture (zone_code);

CREATE TABLE IF NOT EXISTS lieux_overture (
  place_id BIGSERIAL PRIMARY KEY,
  overture_id VARCHAR(80) UNIQUE NOT NULL,
  name TEXT,
  category_raw TEXT,
  category VARCHAR(60) NOT NULL,
  confidence NUMERIC(5,4),
  brand TEXT,
  website TEXT,
  address_text TEXT,
  zone_code VARCHAR(60) REFERENCES zones_geographiques(zone_code),
  geom geometry(Point,4326) NOT NULL,
  geom_utm geometry(Point,32630),
  source_id BIGINT REFERENCES source_catalog(source_id),
  collected_at TIMESTAMP NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_ovp_geom ON lieux_overture USING GIST (geom);
CREATE INDEX IF NOT EXISTS idx_ovp_utm ON lieux_overture USING GIST (geom_utm);
CREATE INDEX IF NOT EXISTS idx_ovp_zone_cat ON lieux_overture (zone_code, category);

CREATE TABLE IF NOT EXISTS lignes_transport (
  feed_code VARCHAR(60) NOT NULL,
  route_id VARCHAR(120) NOT NULL,
  route_short_name TEXT,
  route_long_name TEXT,
  route_type INT,
  source_id BIGINT REFERENCES source_catalog(source_id),
  PRIMARY KEY (feed_code, route_id)
);

CREATE TABLE IF NOT EXISTS arrets_transport (
  stop_pk BIGSERIAL PRIMARY KEY,
  feed_code VARCHAR(60) NOT NULL,
  stop_id VARCHAR(120) NOT NULL,
  stop_name TEXT,
  n_lignes INT,
  zone_code VARCHAR(60) REFERENCES zones_geographiques(zone_code),
  geom geometry(Point,4326) NOT NULL,
  geom_utm geometry(Point,32630),
  source_id BIGINT REFERENCES source_catalog(source_id),
  UNIQUE (feed_code, stop_id)
);
CREATE INDEX IF NOT EXISTS idx_stops_geom ON arrets_transport USING GIST (geom);
CREATE INDEX IF NOT EXISTS idx_stops_utm ON arrets_transport USING GIST (geom_utm);

CREATE TABLE IF NOT EXISTS antennes_reseau (
  antenna_pk BIGSERIAL PRIMARY KEY,
  source_id BIGINT NOT NULL REFERENCES source_catalog(source_id),
  external_id VARCHAR(120) NOT NULL,
  radio VARCHAR(20),
  mcc INT,
  net INT,
  range_m INT,
  reference_period VARCHAR(60),
  zone_code VARCHAR(60) REFERENCES zones_geographiques(zone_code),
  geom geometry(Point,4326) NOT NULL,
  geom_utm geometry(Point,32630),
  UNIQUE (source_id, external_id)
);
CREATE INDEX IF NOT EXISTS idx_ant_geom ON antennes_reseau USING GIST (geom);

-- Canal générique pour les statistiques saisies à la main (ARTCI, ANStat, Banque mondiale...) : la provenance est OBLIGATOIRE
CREATE TABLE IF NOT EXISTS indicateurs_externes (
  indicator_pk BIGSERIAL PRIMARY KEY,
  source_name VARCHAR(200) NOT NULL,
  source_url VARCHAR(700) NOT NULL,
  indicator VARCHAR(200) NOT NULL,
  zone_code VARCHAR(60) REFERENCES zones_geographiques(zone_code),
  commune VARCHAR(120),
  year_ref SMALLINT NOT NULL,
  value NUMERIC(20,4) NOT NULL,
  unit VARCHAR(60),
  notes TEXT,
  loaded_at TIMESTAMP NOT NULL,
  UNIQUE (source_name, indicator, commune, year_ref)
);

-- Migration : tables créées par une version précédente avec des VARCHAR trop courts (sans effet si déjà TEXT)
ALTER TABLE batiments_overture ALTER COLUMN class TYPE TEXT;
ALTER TABLE batiments_overture ALTER COLUMN subtype TYPE TEXT;
ALTER TABLE batiments_overture ALTER COLUMN source_dataset TYPE TEXT;
ALTER TABLE lieux_overture ALTER COLUMN name TYPE TEXT;
ALTER TABLE lieux_overture ALTER COLUMN category_raw TYPE TEXT;
ALTER TABLE lieux_overture ALTER COLUMN brand TYPE TEXT;
ALTER TABLE lieux_overture ALTER COLUMN website TYPE TEXT;
ALTER TABLE lieux_overture ALTER COLUMN address_text TYPE TEXT;
ALTER TABLE lignes_transport ALTER COLUMN route_short_name TYPE TEXT;
ALTER TABLE lignes_transport ALTER COLUMN route_long_name TYPE TEXT;
ALTER TABLE arrets_transport ALTER COLUMN stop_name TYPE TEXT;
