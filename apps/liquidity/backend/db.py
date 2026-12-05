"""Connexion à la base PostgreSQL (Neon) : un moteur SQLAlchemy partagé par l'API (lecture seule).

Variables lues dans le fichier .env à la racine de ce dossier : DB_HOST, DB_PORT, DB_NAME, DB_USER, DB_PASSWORD
(compte de lecture facultatif : DASHBOARD_DB_USER / DASHBOARD_DB_PASSWORD, par exemple le compte « bony »).
Ordre de lecture : .env de l'application, puis .env partagé à la racine de oemi-plateforme, puis (transition) celui de OEMI_Membre1_Pipeline.
"""
import os
import socket
from pathlib import Path
from urllib.parse import quote_plus

from dotenv import dotenv_values
from sqlalchemy import create_engine

ROOT = Path(__file__).resolve().parents[1]

def _charger_env(*fichiers):
    """Lit les .env dans l'ordre ; une valeur vide (modèle .env.example non rempli) est ignorée, la première valeur renseignée gagne."""
    for f in fichiers:
        for k, v in dotenv_values(f).items():
            if v and not os.environ.get(k):
                os.environ[k] = v


_charger_env(ROOT / ".env",                                           # .env propre à l'application (facultatif)
             ROOT.parents[1] / ".env",                                # .env partagé, à la racine de oemi-plateforme
             ROOT.parents[2] / "OEMI_Membre1_Pipeline" / ".env")      # transition : celui du pipeline

_engine = None


def engine():
    global _engine
    if _engine is None:
        if os.getenv("DASHBOARD_DB_USER"):
            os.environ["DB_USER"] = os.environ["DASHBOARD_DB_USER"]
            os.environ["DB_PASSWORD"] = os.getenv("DASHBOARD_DB_PASSWORD", "")
        _engine = _creer_moteur()
    return _engine


def _creer_moteur():
    user = os.getenv("DB_USER", "postgres")
    pw = quote_plus(os.getenv("DB_PASSWORD", ""))
    host = os.getenv("DB_HOST", "127.0.0.1")
    port = os.getenv("DB_PORT", "5432")
    name = os.getenv("DB_NAME", "oemi")
    hebergee = host.endswith((".neon.tech", ".supabase.com", ".supabase.co"))
    # Bases hébergées (Neon, Supabase…) : connexion chiffrée obligatoire. DB_SSLMODE peut forcer une valeur.
    sslmode = os.getenv("DB_SSLMODE") or ("require" if hebergee else None)
    args = {"sslmode": sslmode} if sslmode else {}
    # WSL et certains réseaux n'ont pas d'IPv6 routable alors que le DNS en renvoie une : on impose une adresse IPv4
    # (le nom d'hôte reste utilisé pour le chiffrement). DB_FORCE_IPV4=0 désactive ce comportement.
    if os.getenv("DB_FORCE_IPV4", "1") != "0" and hebergee:
        args["connect_timeout"] = int(os.getenv("DB_CONNECT_TIMEOUT", "30"))  # Neon en veille met quelques secondes à se réveiller
        try:
            addrs = list(dict.fromkeys(a[4][0] for a in socket.getaddrinfo(host, int(port), socket.AF_INET, socket.SOCK_STREAM)))
        except (OSError, ValueError):
            addrs = []
        for ip in addrs:
            try:
                socket.create_connection((ip, int(port)), timeout=5).close()
                args["hostaddr"] = ip
                break
            except OSError:
                continue
    return create_engine(f"postgresql+psycopg://{user}:{pw}@{host}:{port}/{name}", pool_pre_ping=True, connect_args=args)
