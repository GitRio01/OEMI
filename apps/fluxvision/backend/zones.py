"""Intégration des tables ajoutées par le module IPET / zones (lecture seule, aucune table créée ici) :

  resultats.flux_ipet (+ flux_ipet_parametres)   scores IPET par sous-préfecture, calculés par le modèle
  mv_ipet_sources                                 mesures brutes des 5 dimensions (repli tant que flux_ipet est vide)
  v_lieux_metiers                                 lieux (OSM + portail data.gouv.ci) regroupés par famille de métiers
  v_potentiel_activite                            potentiel d'implantation par zone et famille de métiers (score d'espace de marché)

Les données d'activité sont synthétiques ; ce statut est renvoyé tel quel.
"""
from __future__ import annotations

from datetime import date

from fastapi import HTTPException


def _borne(v: int, lo: int, hi: int) -> int:
    return max(lo, min(hi, v))


# ------------------------------------------------------------------ IPET
def ipet(departement: str = "", limite: int = 600):
    """Classement IPET. Si resultats.flux_ipet est vide, renvoie `calcule: false` et les mesures brutes (mv_ipet_sources)."""
    from . import main as m          # import tardif : main.py inclut ce routeur
    limite = _borne(limite, 1, 600)
    f = "AND departement = :d" if departement else ""
    p = {"d": departement} if departement else {}
    r = m.rows(f"SELECT max(periode) AS periode FROM resultats.flux_ipet")
    periode = r[0]["periode"] if r else None
    if periode:
        lignes = m.rows(
            "SELECT i.departement, i.sous_prefecture, i.ipet, i.rang, i.couverture, i.data_status, i.version_modele, "
            "i.score_demographie, i.score_accessibilite, i.score_tissu_economique, i.score_activite, i.score_dynamique_saisonnalite "
            f"FROM resultats.flux_ipet i WHERE i.periode = :per AND i.version_modele = (SELECT max(version_modele) FROM resultats.flux_ipet WHERE periode = :per) "
            f"{f.replace('departement', 'i.departement')} ORDER BY i.rang LIMIT {limite}", per=periode, **p)
        poids = m.rows("SELECT dimension, poids, commentaire FROM resultats.flux_ipet_parametres "
                       "WHERE version_modele = :v ORDER BY dimension", v=lignes[0]["version_modele"] if lignes else "")
        return {"calcule": True, "periode": str(periode), "poids": poids, "unites": lignes,
                "synthetique": True, "note": "Indice mixte : l'activité provient d'une simulation (data_status MIXED)."}
    brut = m.rows(
        "SELECT district, departement, sous_prefecture, population_total, n_transport, n_lieux_osm, n_pois_geofabrik, n_localites, "
        "n_tx_12m, croissance_6m FROM mv_ipet_sources "
        f"WHERE true {f} ORDER BY population_total DESC NULLS LAST LIMIT {limite}", **p)
    return {"calcule": False, "unites": brut, "poids": [], "synthetique": True,
            "note": "L'IPET n'a pas encore été calculé : les mesures brutes des cinq dimensions sont affichées en attendant."}


def ipet_departements():
    from . import main as m          # import tardif : main.py inclut ce routeur
    return m.rows("SELECT departement, count(*) AS n FROM mv_ipet_sources GROUP BY 1 ORDER BY 1")


# ------------------------------------------------------------------ métiers par zone (vue v_lieux_metiers)
def metiers(zone_code: str = ""):
    """Activités par famille de métiers (vue v_lieux_metiers : OSM + portail data.gouv.ci).
    Avec `zone_code` (commune ou sous-préfecture d'Abidjan) : lieux situés dans son contour ; sans : total par famille et par source."""
    from . import main as m
    if zone_code:
        f = m.rows("SELECT l.famille, l.metier, count(*) AS n FROM v_lieux_metiers l JOIN zones_geographiques z ON z.zone_code = :z "
                   "AND ST_Within(l.geom, z.geom) GROUP BY 1, 2 ORDER BY 3 DESC", z=zone_code)
    else:
        f = m.rows("SELECT famille, source_lieu, count(*) AS n FROM v_lieux_metiers GROUP BY 1, 2 ORDER BY 3 DESC")
    return {"zone_code": zone_code or None, "metiers": f,
            "note": "Lieux OpenStreetMap et petits commerces du portail data.gouv.ci : recensement partiel, hors secteur informel non référencé."}


def metiers_zones():
    from . import main as m
    return m.rows("SELECT zone_code, commune, zone_level FROM zones_geographiques WHERE zone_level IN ('COMMUNE','SOUS_PREFECTURE') AND geom IS NOT NULL ORDER BY commune")


# ------------------------------------------------------------------ potentiel d'implantation (vue v_potentiel_activite)
_NOTE_IMPL = ("Score d'espace de marché : compare les lieux recensés à ceux que la population et l'usage de la zone laissent attendre. "
              "Ce n'est pas une prévision de rentabilité. Zones « PARTIELLE » : recensement insuffisant, potentiel probablement surestimé, classées après les autres.")


def implantation(zone_code: str = "", famille: str = "", limite: int = 50):
    """Deux lectures de v_potentiel_activite : `zone_code` -> activités à fort potentiel dans la zone ; `famille` -> meilleures zones pour cette activité."""
    from . import main as m
    limite = _borne(limite, 1, 200)
    if zone_code:
        lignes = m.rows("SELECT famille, n_lieux, lieux_attendus, lieux_manquants, potentiel, niveau, couverture, lieux_pour_1000, reference_pour_1000 "
                        "FROM v_potentiel_activite WHERE zone_code = :z ORDER BY (couverture = 'PARTIELLE'), potentiel DESC, lieux_manquants DESC LIMIT " + str(limite), z=zone_code)
    elif famille:
        lignes = m.rows("SELECT zone_code, sous_prefecture, population, n_lieux, lieux_attendus, lieux_manquants, potentiel, niveau, couverture "
                        "FROM v_potentiel_activite WHERE famille = :f ORDER BY (couverture = 'PARTIELLE'), potentiel DESC, lieux_manquants DESC LIMIT " + str(limite), f=famille)
    else:
        raise HTTPException(status_code=422, detail="Préciser zone_code ou famille.")
    return {"zone_code": zone_code or None, "famille": famille or None, "resultats": lignes, "synthetique": True, "note": _NOTE_IMPL}


def implantation_familles():
    from . import main as m
    return m.rows("SELECT DISTINCT famille FROM v_potentiel_activite ORDER BY 1")


ROUTES = [("/api/ipet", ipet), ("/api/ipet/departements", ipet_departements), ("/api/metiers", metiers), ("/api/metiers/zones", metiers_zones),
          ("/api/implantation", implantation), ("/api/implantation/familles", implantation_familles)]
