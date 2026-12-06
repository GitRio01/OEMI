"""Comptes, mots de passe (PBKDF2), sessions par cookie et contrôle des rôles."""
from __future__ import annotations

import hashlib
import hmac
import json
import secrets
from datetime import datetime, timedelta

from fastapi import Cookie, Depends, HTTPException

import base
import reglages

COOKIE = "oemi_session"
DUREE_SESSION = timedelta(hours=12)
ITERATIONS = 120_000
ITERATIONS_PIN_DEMO = 20_000          # 240 comptes de démonstration : création rapide au 1er lancement
MAX_ECHECS = 5
BLOCAGE = timedelta(minutes=2)


def hacher(mdp: str, iterations: int = ITERATIONS) -> str:
    sel = secrets.token_hex(16)
    h = hashlib.pbkdf2_hmac("sha256", mdp.encode(), bytes.fromhex(sel), iterations).hex()
    return f"pbkdf2_sha256${iterations}${sel}${h}"


def verifier(mdp: str, stocke: str) -> bool:
    try:
        _, it, sel, h = stocke.split("$")
        calc = hashlib.pbkdf2_hmac("sha256", mdp.encode(), bytes.fromhex(sel), int(it)).hex()
        return hmac.compare_digest(calc, h)
    except ValueError:
        return False


def _sha(x: str) -> str:
    return hashlib.sha256(x.encode()).hexdigest()


# --------------------------------------------------------------------------- comptes de départ
COMPTES_ORANGE = [
    # identifiant, nom, rôle, communes (None = tout le réseau), variable du mot de passe
    ("admin.orange", "Administrateur Orange Money", "admin", None, "OEMI_ADMIN_MDP"),
    ("superviseur.sud", "Superviseur zone Sud", "superviseur", ["Marcory", "Koumassi", "Port-Bouët", "Treichville"],
     "OEMI_SUPERVISEUR_MDP"),
]
MDP_DEMO = {"OEMI_ADMIN_MDP": "Orange2026!", "OEMI_SUPERVISEUR_MDP": "Zone2026!"}
PIN_DEMO = "1234"


def creer_comptes(points: list[tuple[str, str]]) -> None:
    """Crée les comptes absents. Hors démo, un mot de passe non défini dans .env bloque la création."""
    existants = {r["identifiant"] for r in base.lignes("SELECT identifiant FROM utilisateur")}
    nouveaux = []
    for ident, nom, role, communes, var in COMPTES_ORANGE:
        if ident in existants:
            continue
        mdp = reglages.get(var) or (MDP_DEMO[var] if reglages.DEMO else None)
        if not mdp:
            raise RuntimeError(f"Définissez {var} dans app_web/.env (mode démo désactivé).")
        nouveaux.append((ident, nom, role, None, json.dumps(communes, ensure_ascii=False) if communes else None, hacher(mdp)))
    pin = reglages.get("OEMI_PIN_AGENTS") or (PIN_DEMO if reglages.DEMO else None)
    for pid, commune in points:
        if pid in existants:
            continue
        if not pin:
            raise RuntimeError("Définissez OEMI_PIN_AGENTS dans app_web/.env (mode démo désactivé).")
        nouveaux.append((pid, f"Point {pid} · {commune}", "agent", pid, None, hacher(pin, ITERATIONS_PIN_DEMO)))
    if nouveaux:
        with base.transaction() as c:
            c.executemany("INSERT INTO utilisateur(identifiant, nom, role, point_id, communes, mdp_hash) VALUES (?, ?, ?, ?, ?, ?)",
                          nouveaux)


# --------------------------------------------------------------------------- sessions
def ouvrir_session(identifiant: str, mdp: str) -> tuple[str, dict]:
    u = base.ligne("SELECT * FROM utilisateur WHERE identifiant = ? AND actif = 1", identifiant.strip())
    if u and u["bloque_jusqua"] and u["bloque_jusqua"] > base.maintenant():
        raise HTTPException(429, "Trop d'essais. Réessayez dans quelques minutes.")
    if not u or not verifier(mdp, u["mdp_hash"]):
        if u:
            echecs = u["echecs"] + 1
            bloque = (datetime.now() + BLOCAGE).isoformat(timespec="seconds") if echecs >= MAX_ECHECS else None
            with base.transaction() as c:
                c.execute("UPDATE utilisateur SET echecs = ?, bloque_jusqua = ? WHERE id = ?",
                          (0 if bloque else echecs, bloque, u["id"]))
        raise HTTPException(401, "Identifiant ou mot de passe incorrect.")
    jeton = secrets.token_urlsafe(32)
    with base.transaction() as c:
        c.execute("UPDATE utilisateur SET echecs = 0, bloque_jusqua = NULL WHERE id = ?", (u["id"],))
        c.execute("DELETE FROM session WHERE expire < ?", (base.maintenant(),))
        c.execute("INSERT INTO session(jeton_hash, utilisateur_id, expire) VALUES (?, ?, ?)",
                  (_sha(jeton), u["id"], (datetime.now() + DUREE_SESSION).isoformat(timespec="seconds")))
    base.journaliser(u["id"], "connexion")
    return jeton, publique(u)


def fermer_session(jeton: str | None) -> None:
    if jeton:
        with base.transaction() as c:
            c.execute("DELETE FROM session WHERE jeton_hash = ?", (_sha(jeton),))


def publique(u: dict) -> dict:
    return {"id": u["id"], "identifiant": u["identifiant"], "nom": u["nom"], "role": u["role"], "point_id": u["point_id"],
            "communes": json.loads(u["communes"]) if u["communes"] else None}


def utilisateur_courant(oemi_session: str | None = Cookie(default=None)) -> dict:
    if not oemi_session:
        raise HTTPException(401, "Connexion requise.")
    u = base.ligne("""SELECT u.* FROM session s JOIN utilisateur u ON u.id = s.utilisateur_id
                      WHERE s.jeton_hash = ? AND s.expire > ? AND u.actif = 1""", _sha(oemi_session), base.maintenant())
    if not u:
        raise HTTPException(401, "Session expirée : reconnectez-vous.")
    return publique(u)


def orange(u: dict = Depends(utilisateur_courant)) -> dict:
    if u["role"] not in ("admin", "superviseur"):
        raise HTTPException(403, "Réservé aux équipes Orange.")
    return u


def administrateur(u: dict = Depends(utilisateur_courant)) -> dict:
    if u["role"] != "admin":
        raise HTTPException(403, "Réservé à l'administrateur.")
    return u


def agent(u: dict = Depends(utilisateur_courant)) -> dict:
    if u["role"] != "agent" or not u["point_id"]:
        raise HTTPException(403, "Réservé aux prestataires Orange Money.")
    return u


def dans_perimetre(u: dict, commune: str) -> bool:
    return u["communes"] is None or commune in u["communes"]
