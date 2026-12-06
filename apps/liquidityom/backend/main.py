"""OEMI Liquidity OM : application web unique pour Orange (vue réseau) et les prestataires Orange Money.

Lancement (depuis app_web/backend) :  python -m uvicorn main:app --host 0.0.0.0 --port 8010
Puis ouvrir http://localhost:8010  (documentation de l'API : /docs)
"""
from __future__ import annotations

import csv
import io
import logging
import threading
from contextlib import asynccontextmanager
from datetime import date, timedelta
from typing import Literal, Optional

from fastapi import Cookie, Depends, FastAPI, HTTPException, Query, Response
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

import base
import notifications
import reglages
import securite as S
from moteur import jours_fr, moteur

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s : %(message)s")
log = logging.getLogger("oemi")


def _demarrer():
    base.initialiser()
    m = moteur()
    S.creer_comptes(list(zip(m.points.point_id, m.points.commune)))
    threading.Thread(target=lambda: m.previsions(date_reference()), daemon=True).start()   # préchauffe le modèle


@asynccontextmanager
async def cycle(_app):
    _demarrer()
    yield


app = FastAPI(title="OEMI Liquidity OM", version="1.0", lifespan=cycle)


# =========================================================================== paramètres
def date_reference() -> str:
    return moteur().borne(base.parametre("date_reference", reglages.DATE_REFERENCE_DEFAUT))


def seuil() -> float:
    return float(base.parametre("seuil_alerte", str(reglages.SEUIL_ALERTE_DEFAUT)))


def solde_point(point_id: str, ref: str) -> dict:
    return base.soldes_declares(ref).get(point_id) or moteur().solde_simule(point_id, ref)


def propre(df) -> list[dict]:
    """DataFrame → enregistrements JSON (NaN → null)."""
    return df.astype(object).where(df.notna(), None).to_dict("records")


def liste_raisons(rs: list[str]) -> str:
    """« Période de paie, Veille de Toussaint » → « période de paie, veille de Toussaint »."""
    return ", ".join(r[:1].lower() + r[1:] for r in rs)


def fcfa(x: float) -> str:
    return f"{int(round(x, -3)):,}".replace(",", " ") + " FCFA"


@app.get("/api/parametres")
def parametres():
    m = moteur()
    return {"date_reference": date_reference(), "date_min": m.date_min.isoformat(), "date_max": m.date_max.isoformat(),
            "seuil_alerte": seuil(), "demo": reglages.DEMO, "sms": notifications.fournisseur(),
            "comptes_demo": ({"orange": [{"identifiant": "admin.orange", "mot_de_passe": S.MDP_DEMO["OEMI_ADMIN_MDP"], "role": "Administrateur"},
                                         {"identifiant": "superviseur.sud", "mot_de_passe": S.MDP_DEMO["OEMI_SUPERVISEUR_MDP"],
                                          "role": "Superviseur (Marcory, Koumassi, Port-Bouët, Treichville)"}],
                              "prestataire": {"identifiant": "OM-ABJ-003 (ou tout point OM-ABJ-001 … 240)", "mot_de_passe": S.PIN_DEMO}}
                             if reglages.DEMO and not reglages.get("OEMI_ADMIN_MDP") else None)}


class ParametresIn(BaseModel):
    date_reference: Optional[date] = None
    seuil_alerte: Optional[float] = Field(None, ge=0.1, le=0.95)


@app.post("/api/admin/parametres")
def modifier_parametres(p: ParametresIn, u: dict = Depends(S.administrateur)):
    if p.date_reference:
        base.definir_parametre("date_reference", moteur().borne(p.date_reference.isoformat()))
    if p.seuil_alerte:
        base.definir_parametre("seuil_alerte", str(p.seuil_alerte))
    base.journaliser(u["id"], "parametres", p.model_dump(mode="json"))
    return parametres()


# =========================================================================== connexion
class ConnexionIn(BaseModel):
    identifiant: str = Field(..., max_length=60)
    mot_de_passe: str = Field(..., max_length=200)


@app.post("/api/connexion")
def connexion(c: ConnexionIn, response: Response):
    jeton, u = S.ouvrir_session(c.identifiant, c.mot_de_passe)
    response.set_cookie(S.COOKIE, jeton, httponly=True, samesite="lax", max_age=int(S.DUREE_SESSION.total_seconds()),
                        secure=reglages.get("OEMI_COOKIE_SECURE", "0") == "1")
    return u


@app.post("/api/deconnexion")
def deconnexion(response: Response, oemi_session: Optional[str] = Cookie(default=None)):
    S.fermer_session(oemi_session)
    response.delete_cookie(S.COOKIE)
    return {"ok": True}


@app.get("/api/moi")
def moi(u: dict = Depends(S.utilisateur_courant)):
    return u


# =========================================================================== prestataire
def _alertes_point(point_id: str, limite: int = 50) -> list[dict]:
    return base.lignes("SELECT * FROM alerte WHERE point_id = ? ORDER BY id DESC LIMIT ?", point_id, limite)


def _demandes_point(point_id: str) -> list[dict]:
    return base.lignes("SELECT * FROM demande WHERE point_id = ? ORDER BY id DESC LIMIT 30", point_id)


@app.get("/api/agent/tableau")
def tableau_agent(u: dict = Depends(S.agent)):
    m, ref, pid = moteur(), date_reference(), u["point_id"]
    s = solde_point(pid, ref)
    proj = m.projection(pid, ref, s["especes"], s["uv"], seuil())
    return {"date_reference": ref, "solde": s, "projection": proj,
            "calendrier": m.calendrier(pid, ref, s["especes"], s["uv"], 30, seuil()),
            "historique": m.historique(pid, ref, 30), "voisins": m.voisins(pid, ref),
            "alertes_non_lues": base.ligne("SELECT COUNT(*) n FROM alerte WHERE point_id = ? AND lu_le IS NULL", pid)["n"],
            "conseil": conseil(proj)}


def conseil(p: dict) -> dict:
    """Phrase d'action pour le prestataire."""
    if p["date_rupture"]:
        j = next(x for x in p["jours"] if x["date"] == p["date_rupture"])
        pourquoi = f" ({liste_raisons(j['raisons'])})" if j["raisons"] else ""
        quand = "demain" if p["jours_avant_rupture"] == 1 else jours_fr(p["date_rupture"])
        return {"niveau": j["niveau"], "titre": f"Risque de manquer d'espèces {quand}{pourquoi}",
                "texte": f"Ayez au moins {fcfa(j['montant_especes'] + j['especes_debut'])} en caisse le matin "
                         f"(soit {fcfa(j['montant_especes'])} de plus que votre fonds de départ)."}
    if p["date_manque_uv"]:
        return {"niveau": "modere", "titre": f"Solde électronique juste {jours_fr(p['date_manque_uv'])}",
                "texte": f"Rechargez environ {fcfa(p['montant_uv_a_prevoir'])} d'UV pour servir les dépôts."}
    return {"niveau": "faible", "titre": "Pas de rupture attendue sur 7 jours",
            "texte": "Vos fonds habituels devraient suffire. Mettez à jour votre solde si la journée est inhabituelle."}


class SoldeIn(BaseModel):
    especes: float = Field(..., ge=0, le=500_000_000)
    uv: float = Field(..., ge=0, le=500_000_000)


@app.post("/api/agent/solde")
def declarer_solde(s: SoldeIn, u: dict = Depends(S.agent)):
    with base.transaction() as c:
        c.execute("INSERT INTO solde(point_id, especes, uv, date_reference, declare_le, declare_par) VALUES (?, ?, ?, ?, ?, ?)",
                  (u["point_id"], s.especes, s.uv, date_reference(), base.maintenant(), u["id"]))
    base.journaliser(u["id"], "solde", s.model_dump())
    return tableau_agent(u)


@app.get("/api/agent/alertes")
def alertes_agent(u: dict = Depends(S.agent)):
    return _alertes_point(u["point_id"])


@app.post("/api/agent/alertes/{alerte_id}/lue")
def alerte_lue(alerte_id: int, u: dict = Depends(S.agent)):
    with base.transaction() as c:
        n = c.execute("UPDATE alerte SET lu_le = COALESCE(lu_le, ?) WHERE id = ? AND point_id = ?",
                      (base.maintenant(), alerte_id, u["point_id"])).rowcount
    if not n:
        raise HTTPException(404, "Alerte introuvable.")
    return {"ok": True}


class DemandeIn(BaseModel):
    type: Literal["especes", "uv"]
    montant: float = Field(..., gt=0, le=200_000_000)
    date_souhaitee: Optional[date] = None
    message: Optional[str] = Field(None, max_length=500)


@app.post("/api/agent/demandes")
def nouvelle_demande(d: DemandeIn, u: dict = Depends(S.agent)):
    with base.transaction() as c:
        c.execute("INSERT INTO demande(point_id, type, montant, date_souhaitee, message, cree_le) VALUES (?, ?, ?, ?, ?, ?)",
                  (u["point_id"], d.type, d.montant, d.date_souhaitee.isoformat() if d.date_souhaitee else None,
                   (d.message or "").strip() or None, base.maintenant()))
    base.journaliser(u["id"], "demande", d.model_dump(mode="json"))
    return _demandes_point(u["point_id"])


@app.get("/api/agent/demandes")
def demandes_agent(u: dict = Depends(S.agent)):
    return _demandes_point(u["point_id"])


# =========================================================================== Orange
def _reseau(u: dict):
    m, ref = moteur(), date_reference()
    df = m.reseau(ref, base.soldes_declares(ref), seuil())
    if u["communes"]:
        df = df[df.commune.isin(u["communes"])]
    nonlues = {r["point_id"]: r["n"] for r in base.lignes(
        "SELECT point_id, COUNT(*) n FROM alerte WHERE lu_le IS NULL GROUP BY point_id")}
    dem = {r["point_id"]: r["n"] for r in base.lignes(
        "SELECT point_id, COUNT(*) n FROM demande WHERE statut IN ('nouvelle', 'planifiee') GROUP BY point_id")}
    df = df.assign(alertes_non_lues=df.point_id.map(nonlues).fillna(0).astype(int),
                   demandes_ouvertes=df.point_id.map(dem).fillna(0).astype(int))
    return ref, df


@app.get("/api/admin/reseau")
def reseau(commune: Optional[str] = None, type: Optional[str] = None, u: dict = Depends(S.orange)):
    ref, df = _reseau(u)
    if commune:
        df = df[df.commune == commune]
    if type:
        df = df[df.type == type]
    loc = (df.groupby("commune").agg(points=("point_id", "size"),
                                     eleve=("niveau", lambda x: int((x == "eleve").sum())),
                                     modere=("niveau", lambda x: int((x == "modere").sum())),
                                     rupture_demain=("jours_avant_rupture", lambda x: int((x == 1).sum())),
                                     risque_moyen=("risque_max", "mean"), montant=("montant_a_prevoir", "sum"),
                                     retraits_7j=("retraits_prevus_7j", "sum"), lat=("lat", "mean"), lon=("lon", "mean"))
           .reset_index().sort_values("eleve", ascending=False))
    par_jour = []
    for h in range(7):
        risques = df.risques.map(lambda r, h=h: r[h] if len(r) > h else 0)
        par_jour.append({"date": (date.fromisoformat(ref) + timedelta(days=h + 1)).isoformat(),
                         "points_a_risque": int((risques >= seuil()).sum()), "risque_moyen": round(float(risques.mean()), 3)})
    ouvertes = base.ligne("SELECT COUNT(*) n FROM demande WHERE statut = 'nouvelle'")["n"]
    kpi = {"points": int(len(df)), "eleve": int((df.niveau == "eleve").sum()), "modere": int((df.niveau == "modere").sum()),
           "rupture_demain": int((df.jours_avant_rupture == 1).sum()), "rupture_7j": int(df.date_rupture.notna().sum()),
           "montant_a_prevoir": float(df.montant_a_prevoir.sum()), "manque_uv": int(df.date_manque_uv.notna().sum()),
           "demandes_nouvelles": int(ouvertes), "soldes_declares": int((df.source_solde == "declaration").sum())}
    return {"date_reference": ref, "seuil": seuil(), "kpi": kpi, "par_jour": par_jour,
            "localites": propre(loc.round({"risque_moyen": 3})),
            "points": propre(df.sort_values(["jours_avant_rupture", "risque_max"], ascending=[True, False], na_position="last"))}


def _verifier_point(u: dict, point_id: str) -> dict:
    m = moteur()
    if point_id not in m.points_idx.index:
        raise HTTPException(404, "Point inconnu.")
    pt = m.points_idx.loc[point_id]
    if not S.dans_perimetre(u, pt.commune):
        raise HTTPException(403, "Ce point est hors de votre périmètre.")
    return pt


@app.get("/api/admin/points/{point_id}")
def fiche_point(point_id: str, u: dict = Depends(S.orange)):
    _verifier_point(u, point_id)
    m, ref = moteur(), date_reference()
    s = solde_point(point_id, ref)
    proj = m.projection(point_id, ref, s["especes"], s["uv"], seuil())
    return {"date_reference": ref, "solde": s, "projection": proj, "conseil": conseil(proj),
            "calendrier": m.calendrier(point_id, ref, s["especes"], s["uv"], 30, seuil()),
            "historique": m.historique(point_id, ref, 30), "voisins": m.voisins(point_id, ref),
            "alertes": _alertes_point(point_id, 20), "demandes": _demandes_point(point_id)}


class AlerteIn(BaseModel):
    point_ids: list[str] = Field(..., min_length=1, max_length=500)
    titre: str = Field(..., min_length=3, max_length=120)
    message: str = Field(..., min_length=3, max_length=600)
    niveau: Literal["info", "attention", "urgent"] = "attention"
    sms: bool = False


def _enregistrer_alertes(u: dict, items: list[dict], origine: str, sms: bool) -> dict:
    tels = {r["point_id"]: r["telephone"] for r in base.lignes("SELECT point_id, telephone FROM utilisateur WHERE role = 'agent'")}
    statuts: dict[str, int] = {}
    with base.transaction() as c:
        for it in items:
            st = notifications.envoyer_sms(tels.get(it["point_id"]), f"Orange Money : {it['titre']}. {it['message']}") if sms else None
            if st:
                statuts[st] = statuts.get(st, 0) + 1
            c.execute("""INSERT INTO alerte(point_id, titre, message, niveau, origine, date_concernee, sms, sms_statut, cree_le, cree_par)
                         VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                      (it["point_id"], it["titre"], it["message"], it["niveau"], origine, it.get("date_concernee"),
                       int(sms), st, base.maintenant(), u["id"]))
    base.journaliser(u["id"], f"alertes_{origine}", {"nombre": len(items), "sms": statuts})
    if statuts:
        log.info("Alertes %s : %d envoyées, SMS %s", origine, len(items), statuts)
    return {"envoyees": len(items), "sms": statuts}


@app.post("/api/admin/alertes")
def envoyer_alertes(a: AlerteIn, u: dict = Depends(S.orange)):
    for pid in a.point_ids:
        _verifier_point(u, pid)
    items = [{"point_id": pid, "titre": a.titre.strip(), "message": a.message.strip(), "niveau": a.niveau} for pid in dict.fromkeys(a.point_ids)]
    return _enregistrer_alertes(u, items, "manuelle", a.sms)


class RegleAuto(BaseModel):
    seuil: Optional[float] = Field(None, ge=0.1, le=0.95)
    horizon_max: int = Field(3, ge=1, le=7)
    communes: Optional[list[str]] = None
    inclure_uv: bool = True
    sms: bool = False
    ignorer_si_deja_alerte: bool = True


def _alertes_auto(r: RegleAuto, u: dict) -> list[dict]:
    ref, df = _reseau(u)
    sl = r.seuil or seuil()
    if r.communes:
        df = df[df.commune.isin(r.communes)]
    deja = set()
    if r.ignorer_si_deja_alerte:
        deja = {x["point_id"] + "|" + (x["date_concernee"] or "") for x in base.lignes(
            "SELECT point_id, date_concernee FROM alerte WHERE origine = 'automatique' AND date_concernee > ?", ref)}
    items = []
    for p in propre(df):
        h = next((i + 1 for i, x in enumerate(p["risques"][:r.horizon_max]) if x >= sl), None)
        if h:
            d = (date.fromisoformat(ref) + timedelta(days=h)).isoformat()
            quand = "demain" if h == 1 else jours_fr(d)
            pourquoi = f" ({liste_raisons(p['raisons_rupture'])})" if p["raisons_rupture"] and p["date_rupture"] == d else ""
            items.append({"point_id": p["point_id"], "commune": p["commune"], "date_concernee": d,
                          "niveau": "urgent" if h == 1 or p["risques"][h - 1] >= 0.8 else "attention",
                          "titre": f"Risque de manque d'espèces {quand}",
                          "message": f"Forte demande de retraits attendue{pourquoi}. Prévoyez au moins {fcfa(p['montant_a_prevoir'])} "
                                     f"de plus que votre fonds habituel, dès le matin.",
                          "risque": p["risques"][h - 1]})
        elif r.inclure_uv and p["date_manque_uv"] and (date.fromisoformat(p["date_manque_uv"]) - date.fromisoformat(ref)).days <= r.horizon_max:
            items.append({"point_id": p["point_id"], "commune": p["commune"], "date_concernee": p["date_manque_uv"], "niveau": "attention",
                          "titre": f"Solde UV insuffisant {jours_fr(p['date_manque_uv'])}",
                          "message": "Les dépôts attendus dépassent votre solde électronique : rechargez vos UV à l'avance.",
                          "risque": None})
    return [i for i in items if f"{i['point_id']}|{i['date_concernee']}" not in deja]


@app.post("/api/admin/alertes/apercu")
def apercu_alertes_auto(r: RegleAuto, u: dict = Depends(S.orange)):
    return _alertes_auto(r, u)


@app.post("/api/admin/alertes/auto")
def envoyer_alertes_auto(r: RegleAuto, u: dict = Depends(S.orange)):
    items = _alertes_auto(r, u)
    return _enregistrer_alertes(u, items, "automatique", r.sms) if items else {"envoyees": 0, "sms": {}}


@app.get("/api/admin/alertes")
def journal_alertes(u: dict = Depends(S.orange), limite: int = Query(200, le=1000)):
    rows = base.lignes("""SELECT a.*, u.nom AS auteur FROM alerte a LEFT JOIN utilisateur u ON u.id = a.cree_par
                          ORDER BY a.id DESC LIMIT ?""", limite)
    pts = moteur().points_idx
    return [dict(r, commune=pts.loc[r["point_id"]].commune) for r in rows if S.dans_perimetre(u, pts.loc[r["point_id"]].commune)]


@app.get("/api/admin/demandes")
def demandes(u: dict = Depends(S.orange)):
    pts = moteur().points_idx
    rows = base.lignes("SELECT * FROM demande ORDER BY CASE statut WHEN 'nouvelle' THEN 0 WHEN 'planifiee' THEN 1 ELSE 2 END, id DESC LIMIT 300")
    return [dict(r, commune=pts.loc[r["point_id"]].commune) for r in rows if S.dans_perimetre(u, pts.loc[r["point_id"]].commune)]


class TraitementIn(BaseModel):
    statut: Literal["planifiee", "livree", "refusee"]
    reponse: Optional[str] = Field(None, max_length=500)


@app.post("/api/admin/demandes/{demande_id}")
def traiter_demande(demande_id: int, t: TraitementIn, u: dict = Depends(S.orange)):
    d = base.ligne("SELECT * FROM demande WHERE id = ?", demande_id)
    if not d:
        raise HTTPException(404, "Demande introuvable.")
    _verifier_point(u, d["point_id"])
    with base.transaction() as c:
        c.execute("UPDATE demande SET statut = ?, reponse = ?, traite_le = ?, traite_par = ? WHERE id = ?",
                  (t.statut, (t.reponse or "").strip() or None, base.maintenant(), u["id"], demande_id))
    libelle = {"planifiee": "planifiée", "livree": "livrée", "refusee": "refusée"}[t.statut]
    _enregistrer_alertes(u, [{"point_id": d["point_id"], "niveau": "info",
                              "titre": f"Votre demande de {fcfa(d['montant'])} est {libelle}",
                              "message": t.reponse or "Consultez l'onglet Demandes pour le détail."}], "manuelle", False)
    return base.ligne("SELECT * FROM demande WHERE id = ?", demande_id)


@app.get("/api/admin/reequilibrage")
def reequilibrage(horizon: int = Query(1, ge=1, le=7), km: float = Query(3.0, ge=0.5, le=10), seuil_itl: float = Query(0.5, ge=0.05, le=0.95),
                  u: dict = Depends(S.orange)):
    recos = moteur().reequilibrage(date_reference(), horizon, km, seuil_itl)
    return [r for r in recos if S.dans_perimetre(u, r["commune"])]


@app.get("/api/admin/rural")
def rural(u: dict = Depends(S.orange)):
    return moteur().rural(date_reference())


@app.get("/api/admin/export.csv")
def export_csv(u: dict = Depends(S.orange)):
    ref, df = _reseau(u)
    cols = ["point_id", "commune", "type", "niveau", "risque_demain", "risque_max", "date_rupture", "jours_avant_rupture",
            "montant_a_prevoir", "autonomie_jours", "date_epuisement", "date_manque_uv", "especes", "uv", "source_solde",
            "retraits_prevus_demain", "retraits_prevus_7j", "alertes_non_lues", "demandes_ouvertes"]
    buf = io.StringIO()
    w = csv.writer(buf, delimiter=";")
    w.writerow(cols)
    for r in propre(df.sort_values("risque_max", ascending=False)[cols]):
        w.writerow(["" if r[c] is None else r[c] for c in cols])
    base.journaliser(u["id"], "export_csv")
    return StreamingResponse(iter(["﻿" + buf.getvalue()]), media_type="text/csv; charset=utf-8",
                             headers={"Content-Disposition": f'attachment; filename="oemi_reseau_{ref}.csv"'})


# =========================================================================== interface
app.mount("/static", StaticFiles(directory=reglages.FRONTEND), name="static")


@app.get("/", include_in_schema=False)
def accueil():
    return FileResponse(reglages.FRONTEND / "index.html", headers={"Cache-Control": "no-cache"})
