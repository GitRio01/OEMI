"""Envoi des alertes par SMS (en plus de la notification dans l'application).

SMS_FOURNISSEUR (app_web/.env) :
  simulation  (défaut) aucun SMS réel : l'envoi est journalisé et marqué « simulé »
  orange      API Orange SMS (developer.orange.com) : ORANGE_SMS_CLIENT_ID, ORANGE_SMS_CLIENT_SECRET,
              ORANGE_SMS_EXPEDITEUR (ex. tel:+2250000) — format à vérifier avec votre contrat Orange Developer
  http        passerelle générique : POST JSON {"numero", "message"} sur SMS_HTTP_URL
"""
from __future__ import annotations

import logging
import time
from urllib.parse import quote

import httpx

import reglages

log = logging.getLogger("oemi.sms")
_jeton: dict = {}


def fournisseur() -> str:
    return (reglages.get("SMS_FOURNISSEUR", "simulation") or "simulation").lower()


def envoyer_sms(numero: str | None, message: str) -> str:
    """Renvoie un statut lisible : simule | envoye | echec: … | sans_numero."""
    f = fournisseur()
    if f == "simulation":
        log.debug("SMS simulé vers %s : %s", numero or "(numéro non renseigné)", message[:80])
        return "simule"
    if not numero:
        return "sans_numero"
    try:
        if f == "orange":
            _orange(numero, message)
        elif f == "http":
            r = httpx.post(reglages.get("SMS_HTTP_URL", ""), json={"numero": numero, "message": message}, timeout=15,
                           headers={"Authorization": f"Bearer {reglages.get('SMS_HTTP_CLE', '')}"})
            r.raise_for_status()
        else:
            return f"echec: fournisseur inconnu ({f})"
        return "envoye"
    except Exception as e:  # noqa: BLE001 — un SMS raté ne doit pas bloquer l'alerte dans l'application
        log.warning("Échec SMS : %s", e)
        return f"echec: {type(e).__name__}"


def _orange(numero: str, message: str) -> None:
    if not _jeton or _jeton["expire"] < time.time():
        r = httpx.post("https://api.orange.com/oauth/v3/token", data={"grant_type": "client_credentials"},
                       auth=(reglages.get("ORANGE_SMS_CLIENT_ID", ""), reglages.get("ORANGE_SMS_CLIENT_SECRET", "")), timeout=15)
        r.raise_for_status()
        d = r.json()
        _jeton.update(valeur=d["access_token"], expire=time.time() + int(d.get("expires_in", 3600)) - 60)
    exp = reglages.get("ORANGE_SMS_EXPEDITEUR", "")
    corps = {"outboundSMSMessageRequest": {"address": f"tel:{numero}", "senderAddress": exp,
                                           "outboundSMSTextMessage": {"message": message[:160]}}}
    r = httpx.post(f"https://api.orange.com/smsmessaging/v1/outbound/{quote(exp, safe='')}/requests", json=corps,
                   headers={"Authorization": f"Bearer {_jeton['valeur']}"}, timeout=15)
    r.raise_for_status()
