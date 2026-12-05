"""Fournisseurs interchangeables pour la voix : reconnaissance (STT), traduction et synthèse (TTS).

Chaque brique se règle par langue dans backend/.env, par exemple :

    STT_FR=whisper_api          STT_BCI=http        STT_BM=nemo_local
    TRAD_BCI=deepseek           TRAD_BM=nllb_local  (TRAD = valeur par défaut)
    TTS_FR=edge_tts             TTS_BCI=http        TTS_BM=mms

Fournisseurs disponibles :
  STT  whisper_api   API compatible OpenAI /audio/transcriptions (OpenAI, Groq…)   [français]
       faster_whisper modèle Whisper local (pip install faster-whisper)            [français]
       http          service externe générique (ex. un fournisseur baoulé)          [baoulé]
       nemo_local    RobotsMali soloni (NeMo), exécuté en local                     [bambara]
       whisper_local Whisper fine-tuné, exécuté en local                           [bambara]
       simulation    renvoie un texte fixe, pour les démos sans service vocal
       aucun
  TRAD nllb_local    NLLB fr<->bambara (oza75), exécuté en local                    [bambara]
       deepseek      traduction par le LLM (qualité baoulé NON garantie : à faire valider)
       http          service de traduction externe
       aucun
  TTS  edge_tts      voix neuronales gratuites (internet requis)                    [français]
       mms           modèle local MMS-TTS (facebook/mms-tts-bam pour le bambara)    [bambara]
       maliba        MALIBA-AI bambara-tts (local, GPU conseillé)                   [bambara]
       http          service externe générique                                      [baoulé]
       aucun

Le fournisseur « http » attend un service qui :
  STT  reçoit POST multipart (champ `audio`, champ `langue`) et renvoie {"texte": "..."}
  TRAD reçoit POST JSON {"texte", "source", "cible"} et renvoie {"texte": "..."}
  TTS  reçoit POST JSON {"texte", "langue"} et renvoie un fichier audio (mp3, wav ou ogg)
Si l'API de votre fournisseur est différente, adaptez les fonctions `_http_*` (une dizaine de lignes).
"""
from __future__ import annotations

import asyncio
import uuid
from pathlib import Path

import httpx

from config import DOSSIER_AUDIO, get

from voix import local_bambara as bm

LANGUES = {"fr": "français", "bci": "baoulé", "bm": "bambara"}
DEFAUTS = {"STT": {"fr": "whisper_api", "bm": "nemo_local"}, "TTS": {"fr": "edge_tts", "bm": "mms"}}


class VoixIndisponible(RuntimeError):
    """Brique vocale non configurée pour cette langue : l'API renvoie un avertissement lisible."""


def _cfg(prefixe: str, langue: str, defaut: str | None = None) -> str:
    defaut = defaut or DEFAUTS.get(prefixe, {}).get(langue, "aucun")
    return (get(f"{prefixe}_{langue.upper()}", defaut) or defaut).lower()


def _trad(langue_locale: str) -> str:
    defaut = "nllb_local" if langue_locale == "bm" else (get("TRAD") or ("deepseek" if get("DEEPSEEK_API_KEY") else "aucun"))
    return (get(f"TRAD_{langue_locale.upper()}") or defaut).lower()


def etat() -> dict:
    return {"stt": {l: _cfg("STT", l) for l in LANGUES},
            "tts": {l: _cfg("TTS", l) for l in LANGUES},
            "traduction": {l: _trad(l) for l in LANGUES if l != "fr"}}


def precharger() -> None:
    if get("PRECHARGER_BAMBARA", "0") == "1":
        bm.precharger(_cfg("STT", "bm"), _trad("bm"), _cfg("TTS", "bm"))


def _local(fn, *args):
    """Appelle un modèle local en traduisant « modèle absent / dépendance manquante » en VoixIndisponible."""
    try:
        return fn(*args)
    except bm.ModeleAbsent as e:
        raise VoixIndisponible(str(e)) from e
    except ImportError as e:
        raise VoixIndisponible(f"Dépendance manquante pour le bambara local ({e.name}) : "
                               "pip install -r requirements-bambara.txt") from e


# =========================================================================== STT
def transcrire(chemin_audio: Path, langue: str) -> str:
    fourn = _cfg("STT", langue)
    if fourn == "nemo_local":
        return _local(bm.stt_nemo, chemin_audio)
    if fourn == "whisper_local":
        return _local(bm.stt_whisper, chemin_audio)
    if fourn == "whisper_api":
        if not get("STT_API_KEY"):
            raise VoixIndisponible("Reconnaissance vocale non configurée (STT_API_KEY manquant).")
        from openai import OpenAI
        client = OpenAI(api_key=get("STT_API_KEY"), base_url=get("STT_BASE_URL", "https://api.openai.com/v1"))
        with open(chemin_audio, "rb") as f:
            r = client.audio.transcriptions.create(model=get("STT_MODEL", "whisper-1"), file=f, language="fr")
        return r.text.strip()
    if fourn == "faster_whisper":
        from faster_whisper import WhisperModel          # dépendance optionnelle
        modele = WhisperModel(get("FASTER_WHISPER_MODEL", "small"), device="cpu", compute_type="int8")
        segments, _ = modele.transcribe(str(chemin_audio), language="fr")
        return " ".join(s.text.strip() for s in segments)
    if fourn == "http":
        return _http_stt(chemin_audio, langue)
    if fourn == "simulation":
        return get(f"STT_SIMULATION_{langue.upper()}", "Je veux ouvrir un maquis à Marcory avec deux millions.")
    raise VoixIndisponible(f"Les notes vocales en {LANGUES.get(langue, langue)} ne sont pas encore prises en charge "
                           f"(aucun service de reconnaissance configuré).")


def _http_stt(chemin: Path, langue: str) -> str:
    url = get(f"STT_{langue.upper()}_URL") or get("STT_HTTP_URL")
    if not url:
        raise VoixIndisponible(f"URL du service de reconnaissance {LANGUES.get(langue)} manquante (STT_{langue.upper()}_URL).")
    h = {"Authorization": f"Bearer {get('VOIX_HTTP_API_KEY')}"} if get("VOIX_HTTP_API_KEY") else {}
    with open(chemin, "rb") as f:
        r = httpx.post(url, files={"audio": (chemin.name, f)}, data={"langue": langue}, headers=h, timeout=60)
    r.raise_for_status()
    return r.json().get("texte") or r.json().get("text", "")


# =========================================================================== traduction
def traduire(texte: str, source: str, cible: str) -> str:
    if source == cible or not texte.strip():
        return texte
    locale = cible if source == "fr" else source
    fourn = _trad(locale)
    if fourn == "nllb_local":
        if locale != "bm":
            raise VoixIndisponible("Le modèle NLLB local ne traduit que le bambara.")
        return _local(bm.traduire_nllb, texte, source, cible)
    if fourn == "deepseek" and get("DEEPSEEK_API_KEY"):
        from openai import OpenAI
        client = OpenAI(api_key=get("DEEPSEEK_API_KEY"), base_url=get("DEEPSEEK_BASE_URL", "https://api.deepseek.com"))
        r = client.chat.completions.create(
            model=get("DEEPSEEK_MODEL", "deepseek-v4-flash"), temperature=0.1, max_tokens=800,
            messages=[{"role": "system", "content":
                       f"Tu es traducteur professionnel {LANGUES[source]} → {LANGUES[cible]} (Côte d'Ivoire). "
                       "Traduis fidèlement le texte, sans rien ajouter ni commenter. Garde les nombres et les noms propres. "
                       "Réponds uniquement par la traduction."},
                      {"role": "user", "content": texte}])
        return (r.choices[0].message.content or "").strip()
    if fourn == "http":
        url = get("TRAD_URL")
        if not url:
            raise VoixIndisponible("URL du service de traduction manquante (TRAD_URL).")
        h = {"Authorization": f"Bearer {get('VOIX_HTTP_API_KEY')}"} if get("VOIX_HTTP_API_KEY") else {}
        r = httpx.post(url, json={"texte": texte, "source": source, "cible": cible}, headers=h, timeout=60)
        r.raise_for_status()
        return r.json().get("texte") or r.json().get("translation", "")
    raise VoixIndisponible(f"La traduction {LANGUES.get(source)} → {LANGUES.get(cible)} n'est pas configurée.")


# =========================================================================== TTS
def synthetiser(texte: str, langue: str) -> Path:
    """Renvoie le chemin d'un fichier audio dans DOSSIER_AUDIO."""
    fourn = _cfg("TTS", langue)
    if fourn == "mms" and langue == "bm" and not get("MMS_TTS_MODELE_BM"):
        return _local(bm.tts_mms, texte)
    if fourn == "maliba":
        return _local(bm.tts_maliba, texte)
    if fourn == "edge_tts":
        import edge_tts
        sortie = DOSSIER_AUDIO / f"{uuid.uuid4().hex}.mp3"
        voix = get(f"EDGE_TTS_VOIX_{langue.upper()}", "fr-FR-DeniseNeural")

        async def _run():
            await edge_tts.Communicate(texte, voix, rate=get("EDGE_TTS_DEBIT", "+0%")).save(str(sortie))
        asyncio.run(_run()) if not _boucle_active() else _executer_hors_boucle(_run)
        return sortie
    if fourn == "mms":
        return _mms_tts(texte, langue)
    if fourn == "http":
        url = get(f"TTS_{langue.upper()}_URL") or get("TTS_HTTP_URL")
        if not url:
            raise VoixIndisponible(f"URL du service de synthèse {LANGUES.get(langue)} manquante (TTS_{langue.upper()}_URL).")
        h = {"Authorization": f"Bearer {get('VOIX_HTTP_API_KEY')}"} if get("VOIX_HTTP_API_KEY") else {}
        r = httpx.post(url, json={"texte": texte, "langue": langue}, headers=h, timeout=90)
        r.raise_for_status()
        ext = {"audio/wav": "wav", "audio/x-wav": "wav", "audio/ogg": "ogg"}.get(r.headers.get("content-type", ""), "mp3")
        sortie = DOSSIER_AUDIO / f"{uuid.uuid4().hex}.{ext}"
        sortie.write_bytes(r.content)
        return sortie
    raise VoixIndisponible(f"La réponse vocale en {LANGUES.get(langue, langue)} n'est pas encore disponible "
                           f"(aucun service de synthèse configuré).")


_MMS: dict = {}


def _mms_tts(texte: str, langue: str) -> Path:
    import numpy as np
    import scipy.io.wavfile
    import torch
    from transformers import AutoTokenizer, VitsModel
    nom = get(f"MMS_TTS_MODELE_{langue.upper()}")
    if not nom:
        raise VoixIndisponible(f"Modèle MMS non indiqué (MMS_TTS_MODELE_{langue.upper()}).")
    if nom not in _MMS:
        _MMS[nom] = (VitsModel.from_pretrained(nom), AutoTokenizer.from_pretrained(nom))
    modele, tok = _MMS[nom]
    with torch.no_grad():
        onde = modele(**tok(texte, return_tensors="pt")).waveform[0].numpy()
    sortie = DOSSIER_AUDIO / f"{uuid.uuid4().hex}.wav"
    scipy.io.wavfile.write(sortie, modele.config.sampling_rate, (onde * 32767).astype(np.int16))
    return sortie


def _boucle_active() -> bool:
    try:
        asyncio.get_running_loop()
        return True
    except RuntimeError:
        return False


def _executer_hors_boucle(coro_fn):
    import concurrent.futures
    with concurrent.futures.ThreadPoolExecutor(1) as ex:
        ex.submit(lambda: asyncio.run(coro_fn())).result()
