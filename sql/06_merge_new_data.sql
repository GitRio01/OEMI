-- Extension additive pour les indicateurs externes livrés à la racine.
-- Ne modifie ni ne supprime aucune table ou donnée existante.
CREATE TABLE IF NOT EXISTS observations_complementaires (
  record_key CHAR(64) PRIMARY KEY,
  source_id BIGINT NOT NULL REFERENCES source_catalog(source_id),
  dataset_code VARCHAR(100) NOT NULL,
  data_domain VARCHAR(80) NOT NULL,
  indicator TEXT NOT NULL,
  category TEXT,
  subcategory TEXT,
  geography_level VARCHAR(60),
  geography_name VARCHAR(180),
  year_ref SMALLINT,
  value NUMERIC(20,4),
  unit VARCHAR(100),
  dimensions_json JSONB NOT NULL DEFAULT '{}'::jsonb,
  raw_json JSONB NOT NULL DEFAULT '{}'::jsonb,
  loaded_at TIMESTAMP NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_obs_compl_domain_geo_year
  ON observations_complementaires(data_domain, geography_level, geography_name, year_ref);
CREATE INDEX IF NOT EXISTS idx_obs_compl_source_indicator
  ON observations_complementaires(source_id, indicator);
