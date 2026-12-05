"""API du conseiller IA commerçant (prototype Max it — Orange Think Tank Challenge 2026).

Lancement :  uvicorn main:app --host 0.0.0.0 --port 8000
Documentation interactive :  http://localhost:8000/docs
"""
from __future__ import annotations

import logging
import re
import uuid
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Literal, Optional

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from pydantic import BaseModel

from agent import agent
from config import DOSSIER_AUDIO, communes_pilotes, get
from modele import charger_modele
from voix import fournisseurs as voix

log = logging.getLogger("conseiller")


@asynccontextmanager
async def _cycle_de_vie(_app):
    import threading
    threading.Thread(target=voix.precharger, daemon=True).start()   # ne bloque pas le démarrage
    yield


app = FastAPI(lifespan=_cycle_de_vie, title="Conseiller IA commerçant — Max it (prototype)", version="0.1")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])
Langue = Literal["fr", "bci", "bm"]
TAILLE_MAX_AUDIO = 10 * 1024 * 1024


class RequeteChat(BaseModel):
    session_id: Optional[str] = None
    message: str
    langue: Langue = "fr"
    commune: Optional[str] = None
    reponse_vocale: bool = False


class ReponseChat(BaseModel):
    session_id: str
    langue: str
    texte: str
    texte_fr: str
    transcription: Optional[str] = None
    transcription_fr: Optional[str] = None
    audio_url: Optional[str] = None
    cartes: list = []
    avertissements: list[str] = []
    moteur: str


def _pour_la_voix(texte: str) -> str:
    t = re.sub(r"[*_#`>]+", "", texte)
    t = re.sub(r"^\s*[-•]\s*", "", t, flags=re.M)
    return re.sub(r"\s+", " ", t).strip()


def _traiter(session_id: str, texte: str, langue: str, commune: str | None, vocal: bool,
             transcription: str | None = None) -> ReponseChat:
    avert: list[str] = []
    texte_fr = texte
    if langue != "fr":
        try:
            texte_fr = voix.traduire(texte, langue, "fr")
        except voix.VoixIndisponible as e:
            avert.append(f"{e} Le message a été transmis tel quel.")
        except Exception as e:  # noqa: BLE001 — modèle local en erreur
            log.exception("Erreur traduction")
            avert.append(f"La traduction a échoué ({type(e).__name__}) : message transmis tel quel.")
    try:
        rep = agent.repondre(session_id, texte_fr, commune=commune, mode_vocal=vocal)
    except Exception as e:  # noqa: BLE001 — erreur du fournisseur d'IA
        log.exception("Erreur IA")
        raise HTTPException(502, f"Le service d'IA n'a pas répondu : {type(e).__name__}. Réessayez dans un instant.") from e
    sortie, langue_sortie = rep.texte, langue
    if langue != "fr":
        try:
            sortie = voix.traduire(rep.texte, "fr", langue)
        except Exception as e:  # noqa: BLE001 — VoixIndisponible ou modèle local en erreur
            if not isinstance(e, voix.VoixIndisponible):
                log.exception("Erreur traduction")
            avert.append(f"{e if isinstance(e, voix.VoixIndisponible) else 'La traduction a échoué.'} Réponse donnée en français.")
            sortie, langue_sortie = rep.texte, "fr"
    audio_url = None
    if vocal:
        try:
            audio_url = f"/api/audio/{voix.synthetiser(_pour_la_voix(sortie), langue_sortie).name}"
        except voix.VoixIndisponible as e:
            if langue_sortie != "fr":
                avert.append(f"{e} Réponse vocale donnée en français.")
                try:
                    audio_url = f"/api/audio/{voix.synthetiser(_pour_la_voix(rep.texte), 'fr').name}"
                except voix.VoixIndisponible as e2:
                    avert.append(str(e2))
            else:
                avert.append(str(e))
        except Exception as e:  # noqa: BLE001 — service vocal en panne : on garde la réponse écrite
            log.exception("Erreur synthèse vocale")
            avert.append(f"La réponse vocale a échoué ({type(e).__name__}) : voici la réponse écrite.")
    return ReponseChat(session_id=session_id, langue=langue_sortie, texte=sortie, texte_fr=rep.texte,
                       transcription=transcription, transcription_fr=texte_fr if transcription else None,
                       audio_url=audio_url, cartes=rep.cartes, avertissements=avert, moteur=rep.moteur)


@app.get("/api/sante")
def sante():
    m = charger_modele()
    return {"ok": True, "ia": f"deepseek:{get('DEEPSEEK_MODEL', 'deepseek-v4-flash')}" if get("DEEPSEEK_API_KEY") else "demo (sans clé DeepSeek)",
            "modele": m.description(), "voix": voix.etat(), "communes_pilotes": communes_pilotes()}


@app.get("/api/communes")
def communes():
    return charger_modele().communes()


@app.get("/api/activites")
def activites():
    return charger_modele().activites()


@app.post("/api/chat", response_model=ReponseChat)
def chat(req: RequeteChat):
    if not req.message.strip():
        raise HTTPException(400, "Message vide.")
    return _traiter(req.session_id or uuid.uuid4().hex, req.message.strip()[:2000], req.langue, req.commune, req.reponse_vocale)


@app.post("/api/voix", response_model=ReponseChat)
def note_vocale(audio: UploadFile = File(...), session_id: Optional[str] = Form(None), langue: Langue = Form("fr"),
                commune: Optional[str] = Form(None), reponse_vocale: bool = Form(True)):
    contenu = audio.file.read(TAILLE_MAX_AUDIO + 1)
    if len(contenu) > TAILLE_MAX_AUDIO:
        raise HTTPException(413, "Note vocale trop longue (10 Mo au maximum).")
    ext = Path(audio.filename or "note.m4a").suffix.lower() or ".m4a"
    chemin = DOSSIER_AUDIO / f"entree_{uuid.uuid4().hex}{ext if re.fullmatch(r'\.[a-z0-9]{2,4}', ext) else '.m4a'}"
    chemin.write_bytes(contenu)
    try:
        texte = voix.transcrire(chemin, langue)
    except voix.VoixIndisponible as e:
        raise HTTPException(422, str(e)) from e
    except Exception as e:  # noqa: BLE001 — modèle local ou conversion audio en erreur
        log.exception("Erreur reconnaissance vocale")
        raise HTTPException(500, f"La reconnaissance vocale a échoué ({type(e).__name__}). Réessayez ou écrivez votre message.") from e
    finally:
        chemin.unlink(missing_ok=True)                    # la voix du client n'est pas conservée
    if not texte.strip():
        raise HTTPException(422, "Je n'ai rien entendu dans la note vocale. Pouvez-vous la renvoyer ?")
    return _traiter(session_id or uuid.uuid4().hex, texte, langue, commune, reponse_vocale, transcription=texte)


@app.get("/api/audio/{nom}")
def audio(nom: str):
    if not re.fullmatch(r"[0-9a-f]{32}\.(mp3|wav|ogg)", nom):
        raise HTTPException(404)
    f = DOSSIER_AUDIO / nom
    if not f.is_file():
        raise HTTPException(404)
    return FileResponse(f, media_type={"mp3": "audio/mpeg", "wav": "audio/wav", "ogg": "audio/ogg"}[nom.rsplit(".", 1)[1]])


@app.post("/api/session/{session_id}/reinitialiser")
def reinitialiser(session_id: str):
    agent.reinitialiser(session_id)
    return {"ok": True}
