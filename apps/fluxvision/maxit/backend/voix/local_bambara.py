"""Modèles bambara exécutés EN LOCAL (aucun appel internet une fois les modèles téléchargés).

Téléchargement : python telecharger_modeles_bambara.py   (voir README « Bambara en local »)
Les modèles sont rangés dans backend/modeles_locaux/<nom>/ et chargés une seule fois (cache mémoire).

  Brique         Fournisseur      Modèle par défaut                               Licence
  reconnaissance nemo_local       RobotsMali/soloni-114m-tdt-ctc-v3 (NeMo)        CC-BY-4.0
                 whisper_local    tout Whisper fine-tuné bambara (transformers)   selon modèle
  traduction     nllb_local       Youssouf0123/bambara-french-nllb (NLLB-600M)    CC-BY-NC-4.0 (accès libre)
                                  (autre choix : BM_TRAD_DEPOT=facebook/nllb-200-distilled-600M, NLLB d'origine)
  synthèse       mms              facebook/mms-tts-bam (léger, CPU)               CC-BY-NC-4.0
                 maliba           MALIBA-AI/bambara-tts via le SDK maliba_ai      accès conditionnel, GPU conseillé

Licences « NC » : usage non commercial uniquement → prototype / soutenance. Un déploiement Orange
exigerait un accord avec les auteurs ou un modèle sous licence commerciale.
"""
from __future__ import annotations

import logging
import re
import subprocess
import threading
import uuid
from pathlib import Path

from config import DOSSIER_AUDIO, get

log = logging.getLogger("conseiller.bambara")
RACINE = Path(__file__).resolve().parent.parent
DOSSIER_MODELES = RACINE / "modeles_locaux"

# Nom du dépôt Hugging Face -> sous-dossier local (utilisé aussi par le script de téléchargement)
MODELES = {
    "stt": "RobotsMali/soloni-114m-tdt-ctc-v3",
    "trad": get("BM_TRAD_DEPOT") or "Youssouf0123/bambara-french-nllb",
    "tts": "facebook/mms-tts-bam",
}

_cache: dict = {}
_verrou = threading.Lock()


class ModeleAbsent(RuntimeError):
    pass


def dossier_local(depot: str) -> Path:
    return DOSSIER_MODELES / depot.split("/")[-1]


def _chemin(cle_env: str, depot_defaut: str) -> Path:
    """Chemin du modèle : variable d'environnement (dossier ou fichier) sinon modeles_locaux/<nom>."""
    p = Path(get(cle_env) or dossier_local(depot_defaut))
    if not p.is_absolute():
        p = RACINE / p
    if not p.exists():
        raise ModeleAbsent(f"Modèle bambara introuvable : {p}. Lancez « python telecharger_modeles_bambara.py ».")
    return p


def _device() -> str:
    try:
        import torch
        return "cuda" if torch.cuda.is_available() and get("BM_DEVICE", "auto") != "cpu" else "cpu"
    except ImportError:
        return "cpu"


def _charge(cle: str, fabrique):
    if cle not in _cache:
        with _verrou:
            if cle not in _cache:
                log.info("Chargement du modèle %s…", cle)
                _cache[cle] = fabrique()
    return _cache[cle]


# ======================================================================= audio
def vers_wav16k(source: Path) -> Path:
    """Convertit la note du téléphone (m4a/aac/webm…) en WAV mono 16 kHz, format attendu par les modèles."""
    try:
        import imageio_ffmpeg
        ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()          # ffmpeg embarqué (pratique sous Windows)
    except ImportError:
        ffmpeg = "ffmpeg"
    sortie = source.with_name(source.stem + "_16k.wav")
    r = subprocess.run([ffmpeg, "-y", "-loglevel", "error", "-i", str(source), "-ac", "1", "-ar", "16000", str(sortie)],
                       capture_output=True, text=True, timeout=120)
    if r.returncode != 0 or not sortie.exists():
        raise RuntimeError(f"Conversion audio impossible (ffmpeg) : {r.stderr.strip()[:200]}")
    return sortie


# ======================================================================= reconnaissance
def stt_nemo(audio: Path) -> str:
    p = _chemin("BM_STT_CHEMIN", MODELES["stt"])

    def fabrique():
        import nemo.collections.asr as nemo_asr
        fichier = p if p.is_file() else next(p.glob("*.nemo"), None)
        if fichier is None:
            raise ModeleAbsent(f"Aucun fichier .nemo dans {p}.")
        m = nemo_asr.models.ASRModel.restore_from(str(fichier), map_location=_device())
        m.eval()
        try:                                          # contournement documenté « CUDA error: invalid argument »
            dec = m.cfg.decoding
            dec.greedy.use_cuda_graph_decoder = False
            m.change_decoding_strategy(decoding_cfg=dec)
        except Exception:                             # noqa: BLE001 — option absente selon la version de NeMo
            pass
        if get("BM_STT_DECODAGE", "tdt").lower() == "ctc":
            m.change_decoding_strategy(decoder_type="ctc", decoding_cfg=m.cfg.aux_ctc.decoding)
        return m

    modele = _charge("stt_nemo", fabrique)
    wav = vers_wav16k(audio)
    try:
        sortie = modele.transcribe([str(wav)], batch_size=1, verbose=False)
    finally:
        wav.unlink(missing_ok=True)
    if isinstance(sortie, tuple):                     # certaines versions renvoient (meilleures, toutes)
        sortie = sortie[0]
    h = sortie[0]
    return (getattr(h, "text", h) or "").strip()


def stt_whisper(audio: Path) -> str:
    p = _chemin("BM_STT_WHISPER_CHEMIN", get("BM_STT_WHISPER_DEPOT", "oza75/whisper-bambara-asr-002"))

    def fabrique():
        from transformers import pipeline
        return pipeline("automatic-speech-recognition", model=str(p), device=0 if _device() == "cuda" else -1)

    asr = _charge("stt_whisper", fabrique)
    wav = vers_wav16k(audio)
    try:
        return asr(str(wav), chunk_length_s=30)["text"].strip()
    finally:
        wav.unlink(missing_ok=True)


# ======================================================================= traduction
CODES = {"fr": "fra_Latn", "bm": "bam_Latn"}


def _phrases(texte: str, maxi: int = 350) -> list[str]:
    """Découpe en phrases (NLLB traduit mal les textes longs) en regroupant les plus courtes."""
    morceaux, cour = [], ""
    for ph in re.split(r"(?<=[.!?…])\s+|\n+", texte.strip()):
        if not ph.strip():
            continue
        if cour and len(cour) + len(ph) > maxi:
            morceaux.append(cour)
            cour = ph
        else:
            cour = f"{cour} {ph}".strip()
    if cour:
        morceaux.append(cour)
    return morceaux


def traduire_nllb(texte: str, source: str, cible: str) -> str:
    p = _chemin("BM_TRAD_CHEMIN", MODELES["trad"])

    def fabrique():
        from transformers import AutoModelForSeq2SeqLM, AutoTokenizer
        tok = AutoTokenizer.from_pretrained(str(p))
        mod = AutoModelForSeq2SeqLM.from_pretrained(str(p)).to(_device()).eval()
        return tok, mod

    import torch
    tok, mod = _charge("trad_nllb", fabrique)
    src = get(f"NLLB_CODE_{source.upper()}", CODES[source])
    tgt = get(f"NLLB_CODE_{cible.upper()}", CODES[cible])
    tok.src_lang = src
    bos = tok.convert_tokens_to_ids(tgt)
    if bos is None or bos == tok.unk_token_id:
        raise RuntimeError(f"Code langue {tgt} inconnu du modèle de traduction (réglez NLLB_CODE_{cible.upper()}).")
    resultats = []
    for morceau in _phrases(texte):
        entree = tok(morceau, return_tensors="pt", truncation=True, max_length=256).to(mod.device)
        with torch.no_grad():
            ids = mod.generate(**entree, forced_bos_token_id=bos, max_new_tokens=256, num_beams=4)
        resultats.append(tok.batch_decode(ids, skip_special_tokens=True)[0].strip())
    return " ".join(resultats)


# ======================================================================= synthèse
def _ecrire_wav(onde, taux: int) -> Path:
    import numpy as np
    import scipy.io.wavfile
    onde = np.asarray(onde, dtype=np.float32).reshape(-1)
    pic = float(np.abs(onde).max() or 1.0)
    sortie = DOSSIER_AUDIO / f"{uuid.uuid4().hex}.wav"
    scipy.io.wavfile.write(sortie, taux, (onde / max(pic, 1.0) * 32767).astype(np.int16))
    return sortie


def tts_mms(texte: str) -> Path:
    p = _chemin("BM_TTS_CHEMIN", MODELES["tts"])

    def fabrique():
        from transformers import AutoTokenizer, VitsModel
        return VitsModel.from_pretrained(str(p)).to(_device()).eval(), AutoTokenizer.from_pretrained(str(p))

    import numpy as np
    import torch
    mod, tok = _charge("tts_mms", fabrique)
    taux = mod.config.sampling_rate
    silence = np.zeros(int(0.25 * taux), dtype=np.float32)
    ondes = []
    for morceau in _phrases(texte, 200):
        entree = tok(morceau.lower(), return_tensors="pt").to(mod.device)
        if entree["input_ids"].shape[-1] == 0:
            continue
        with torch.no_grad():
            ondes += [mod(**entree).waveform[0].cpu().numpy(), silence]
    if not ondes:
        raise RuntimeError("Texte vide après nettoyage : rien à prononcer.")
    return _ecrire_wav(np.concatenate(ondes), taux)


def tts_maliba(texte: str) -> Path:
    def fabrique():
        from maliba_ai.tts import BambaraTTSInference
        return BambaraTTSInference()

    import numpy as np
    from maliba_ai.config import speakers as voix_maliba
    tts = _charge("tts_maliba", fabrique)
    locuteur = getattr(voix_maliba, get("MALIBA_LOCUTEUR", "Bourama"))
    ondes = [np.asarray(tts.generate_speech(m, speaker_id=locuteur), dtype=np.float32).reshape(-1)
             for m in _phrases(texte, 200)]
    return _ecrire_wav(np.concatenate(ondes), 16000)


def precharger(stt: str, trad: str, tts: str) -> None:
    """Charge les modèles au démarrage pour que la première note vocale ne soit pas lente."""
    try:
        if trad == "nllb_local":
            traduire_nllb("Bonjour.", "fr", "bm")
        if tts == "mms":
            tts_mms("i ni ce").unlink(missing_ok=True)
        log.info("Modèles bambara prêts (traduction=%s, synthèse=%s, reconnaissance=%s au premier appel).", trad, tts, stt)
    except Exception as e:  # noqa: BLE001 — le serveur démarre quand même, l'erreur reviendra en avertissement
        log.warning("Préchargement bambara incomplet : %s", e)
