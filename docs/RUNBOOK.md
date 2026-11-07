# Runbook d'exploitation (aide-mémoire)

Procédure complète et dépannage : **`docs/GUIDE_PAS_A_PAS.md`**.

| Besoin | Commande (PowerShell, environnement `.venv` activé) |
|---|---|
| Tout rejouer sans Internet | `python src\run_pipeline.py --offline --with-synthetic` |
| Avec OSM + limites + inventaire | `python src\run_pipeline.py --offline --with-osm --with-boundaries --with-inventory --with-synthetic` |
| Une seule commune OSM | `python src\extract_osm.py --communes Cocody` puis `python src\load_all.py` |
| Recharger après ajout de CSV | `python src\load_all.py` |
| Tests | `python -m pytest -q tests` |
| Sauvegarde | `pg_dump -U postgres -d oemi -Fc -f sauvegarde_oemi.dump` |
| Partager le code et une base restaurable via GitHub | `docs/GUIDE_GITHUB_PARTAGE.md` |

Contrôles SQL utiles :
```sql
SELECT * FROM v_derniere_execution_qualite ORDER BY status DESC;
SELECT run_id, status, loaded_count, rejected_count FROM etl_runs ORDER BY started_at DESC;
SELECT zone_code, ST_IsValid(geom), ST_SRID(geom) FROM zones_geographiques WHERE geom IS NOT NULL;
```
Le chargement est **idempotent** (UPSERT `ON CONFLICT`) : relancer ne crée pas de doublons.
