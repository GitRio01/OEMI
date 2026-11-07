-- Stockage additif des géométries OSM du GeoPackage Geofabrik.
-- Les géométries complètes et les attributs source sont conservés sans réécrire lieux_osm.
CREATE TABLE IF NOT EXISTS osm_geofabrik_features (
  feature_key CHAR(64) PRIMARY KEY,
  source_id BIGINT NOT NULL REFERENCES source_catalog(source_id),
  layer_name VARCHAR(80) NOT NULL,
  source_layers TEXT[] NOT NULL,
  osm_id VARCHAR(24) NOT NULL,
  osm_type VARCHAR(20),
  fclass VARCHAR(100),
  category VARCHAR(60),
  name TEXT,
  attributes_json JSONB NOT NULL DEFAULT '{}'::jsonb,
  geom geometry(Geometry,4326) NOT NULL,
  collected_at TIMESTAMP NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_osm_geofabrik_layer_class
  ON osm_geofabrik_features(layer_name, category, fclass);
CREATE INDEX IF NOT EXISTS idx_osm_geofabrik_id
  ON osm_geofabrik_features(osm_type, osm_id);
CREATE INDEX IF NOT EXISTS idx_osm_geofabrik_geom
  ON osm_geofabrik_features USING GIST(geom);
