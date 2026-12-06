"""Base SQLite de l'application : comptes, sessions, soldes déclarés, alertes, demandes, journal.

Fichier : app_web/donnees_app/oemi_app.sqlite3 (créé au premier lancement, non versionné).
"""
from __future__ import annotations

import json
import sqlite3
import threading
from contextlib import contextmanager
from datetime import datetime

import reglages

SCHEMA = """
CREATE TABLE IF NOT EXISTS utilisateur (
    id INTEGER PRIMARY KEY,
    identifiant TEXT UNIQUE NOT NULL,
    nom TEXT NOT NULL,
    role TEXT NOT NULL CHECK (role IN ('admin', 'superviseur', 'agent')),
    point_id TEXT,
    communes TEXT,                       -- JSON : périmètre d'un superviseur (NULL = tout le réseau)
    telephone TEXT,
    mdp_hash TEXT NOT NULL,
    actif INTEGER NOT NULL DEFAULT 1,
    echecs INTEGER NOT NULL DEFAULT 0,
    bloque_jusqua TEXT
);
CREATE TABLE IF NOT EXISTS session (
    jeton_hash TEXT PRIMARY KEY,
    utilisateur_id INTEGER NOT NULL REFERENCES utilisateur(id),
    expire TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS solde (
    id INTEGER PRIMARY KEY,
    point_id TEXT NOT NULL,
    especes REAL NOT NULL,
    uv REAL NOT NULL,
    date_reference TEXT NOT NULL,        -- « aujourd'hui » de la démonstration au moment de la déclaration
    declare_le TEXT NOT NULL,
    declare_par INTEGER REFERENCES utilisateur(id)
);
CREATE INDEX IF NOT EXISTS ix_solde_point ON solde(point_id, id);
CREATE TABLE IF NOT EXISTS alerte (
    id INTEGER PRIMARY KEY,
    point_id TEXT NOT NULL,
    titre TEXT NOT NULL,
    message TEXT NOT NULL,
    niveau TEXT NOT NULL CHECK (niveau IN ('info', 'attention', 'urgent')),
    origine TEXT NOT NULL,               -- manuelle | automatique
    date_concernee TEXT,
    sms INTEGER NOT NULL DEFAULT 0,
    sms_statut TEXT,
    cree_le TEXT NOT NULL,
    cree_par INTEGER REFERENCES utilisateur(id),
    lu_le TEXT
);
CREATE INDEX IF NOT EXISTS ix_alerte_point ON alerte(point_id, id);
CREATE TABLE IF NOT EXISTS demande (
    id INTEGER PRIMARY KEY,
    point_id TEXT NOT NULL,
    type TEXT NOT NULL CHECK (type IN ('especes', 'uv')),
    montant REAL NOT NULL,
    date_souhaitee TEXT,
    message TEXT,
    statut TEXT NOT NULL DEFAULT 'nouvelle' CHECK (statut IN ('nouvelle', 'planifiee', 'livree', 'refusee')),
    reponse TEXT,
    cree_le TEXT NOT NULL,
    traite_le TEXT,
    traite_par INTEGER REFERENCES utilisateur(id)
);
CREATE TABLE IF NOT EXISTS parametre (cle TEXT PRIMARY KEY, valeur TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS journal (
    id INTEGER PRIMARY KEY,
    le TEXT NOT NULL,
    utilisateur_id INTEGER,
    action TEXT NOT NULL,
    detail TEXT
);
"""

_local = threading.local()


def maintenant() -> str:
    return datetime.now().isoformat(timespec="seconds")


def connexion() -> sqlite3.Connection:
    c = getattr(_local, "c", None)
    if c is None:
        c = sqlite3.connect(reglages.base_sqlite(), check_same_thread=False, timeout=10)
        c.row_factory = sqlite3.Row
        c.execute("PRAGMA foreign_keys = ON")
        c.execute("PRAGMA journal_mode = WAL")
        _local.c = c
    return c


@contextmanager
def transaction():
    c = connexion()
    try:
        yield c
        c.commit()
    except Exception:
        c.rollback()
        raise


def lignes(sql: str, *args) -> list[dict]:
    return [dict(r) for r in connexion().execute(sql, args).fetchall()]


def ligne(sql: str, *args) -> dict | None:
    r = connexion().execute(sql, args).fetchone()
    return dict(r) if r else None


def initialiser() -> None:
    with transaction() as c:
        c.executescript(SCHEMA)


def parametre(cle: str, defaut: str | None = None) -> str | None:
    r = ligne("SELECT valeur FROM parametre WHERE cle = ?", cle)
    return r["valeur"] if r else defaut


def definir_parametre(cle: str, valeur: str) -> None:
    with transaction() as c:
        c.execute("INSERT INTO parametre(cle, valeur) VALUES (?, ?) ON CONFLICT(cle) DO UPDATE SET valeur = excluded.valeur",
                  (cle, valeur))


def journaliser(utilisateur_id: int | None, action: str, detail: dict | str | None = None) -> None:
    with transaction() as c:
        c.execute("INSERT INTO journal(le, utilisateur_id, action, detail) VALUES (?, ?, ?, ?)",
                  (maintenant(), utilisateur_id, action,
                   json.dumps(detail, ensure_ascii=False) if isinstance(detail, dict) else detail))


def soldes_declares(date_reference: str) -> dict[str, dict]:
    """Dernier solde déclaré par point pour la date de référence courante."""
    rows = lignes("""SELECT s.point_id, s.especes, s.uv, s.declare_le FROM solde s
                     JOIN (SELECT point_id, MAX(id) AS id FROM solde WHERE date_reference = ? GROUP BY point_id) d
                     ON d.id = s.id""", date_reference)
    return {r["point_id"]: {"especes": r["especes"], "uv": r["uv"], "source": "declaration", "declare_le": r["declare_le"]}
            for r in rows}
