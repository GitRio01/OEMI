"""Intégration des tables ajoutées par le module IPET / zones (lecture seule, aucune table créée ici) :

  resultats.flux_ipet (+ flux_ipet_parametres)   scores IPET par sous-préfecture, calculés par le modèle
  mv_ipet_sources                                 mesures brutes des 5 dimensions (repli tant que flux_ipet est vide)
  resultats.flux_frequentation_zone               fréquentation observée / prévue par carreau de 2 km
  v_frequentation_indicateurs, v_previsions_courantes, v_zone_contexte_carreau   vues dérivées

Les carreaux (zones_geographiques, zone_level = 'CARREAU') ne sont pas les hexagones H3 : ils ont leur propre série.
Toutes les données de fréquentation sont synthétiques (est_synthetique) ; ce statut est renvoyé tel quel.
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


# ------------------------------------------------------------------ zones (carreaux 2 km)
def zones_indicateurs():
    """Un carreau par ligne : fréquentation moyenne 90 j, croissance annuelle, scores, contexte OSM."""
    from . import main as m          # import tardif : main.py inclut ce routeur
    return {"zones": m.rows(
        "SELECT i.zone_code, i.commune, i.type_zone, i.frequentation_moy_jour, i.croissance_yoy_pct, "
        "i.score_frequentation_0_100, i.score_dynamique_0_100, i.fenetre_fin, c.surface_km2, c.nb_lieux_osm, c.nb_supermarches, c.nb_arrets_transport, "
        "ST_Y(ST_PointOnSurface(z.geom)) AS lat, ST_X(ST_PointOnSurface(z.geom)) AS lon "
        "FROM v_frequentation_indicateurs i JOIN v_zone_contexte_carreau c USING (zone_code) "
        "JOIN zones_geographiques z USING (zone_code) ORDER BY i.frequentation_moy_jour DESC"),
        "synthetique": True}


def zone_serie(zone_code: str, jours: int = 180):
    """Série observée des derniers jours + prévision courante (intervalle 80 %) d'un carreau."""
    from . import main as m          # import tardif : main.py inclut ce routeur
    jours = _borne(jours, 7, 730)
    obs = m.rows("SELECT date, frequentation FROM resultats.flux_frequentation_zone WHERE zone_code = :z AND nature = 'OBSERVE' "
                 "AND date > (SELECT max(date) FROM resultats.flux_frequentation_zone WHERE nature = 'OBSERVE') - :j ORDER BY date", z=zone_code, j=jours)
    if not obs:
        raise HTTPException(404, "Aucune donnée pour cette zone.")
    prev = m.rows("SELECT date_prevue AS date, valeur_prevue, borne_basse, borne_haute, modele FROM v_previsions_courantes "
                  "WHERE zone_code = :z ORDER BY date_prevue", z=zone_code)
    return {"zone_code": zone_code, "observe": obs, "prevu": prev, "synthetique": True}


def zone_metriques():
    from . import main as m          # import tardif : main.py inclut ce routeur
    r = m.one("SELECT contenu FROM resultats.flux_metrics")
    import json
    return json.loads(r["contenu"]).get("frequentation_zone", {})


ROUTES = [("/api/ipet", ipet), ("/api/ipet/departements", ipet_departements), ("/api/zones/indicateurs", zones_indicateurs),
          ("/api/zones/serie", zone_serie), ("/api/zones/metriques", zone_metriques)]
