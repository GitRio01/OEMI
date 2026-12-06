"""Tests de l'API : agent avec DeepSeek simulé (appels d'outils), notes vocales, erreurs.

Lancer :  python -m pytest -q   (depuis backend/)
"""
import io
import json
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import config  # noqa: E402
from agent import agent  # noqa: E402


def _msg(content=None, tool_calls=None):
    return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=content, tool_calls=tool_calls))])


def _tool(id_, name, args):
    return SimpleNamespace(id=id_, type="function", function=SimpleNamespace(name=name, arguments=json.dumps(args)))


class FauxDeepSeek:
    """Rejoue un scénario : 1er appel → demande l'outil evaluer_activite ; 2e appel → réponse finale."""

    def __init__(self):
        self.appels = []
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self._create))

    def _create(self, **kw):
        self.appels.append(kw)
        if len(self.appels) == 1:
            return _msg(tool_calls=[_tool("c1", "evaluer_activite", {"commune": "Marcory", "activite": "maquis", "budget_fcfa": 2000000})])
        outil = [m for m in kw["messages"] if m["role"] == "tool"][-1]
        r = json.loads(outil["content"])
        return _msg(content=f"C'est possible, mais il faut bien préparer : score {r['score']:.0f}/100.")


@pytest.fixture
def client(monkeypatch):
    from fastapi.testclient import TestClient
    import main
    config.conf.cache_clear()
    return TestClient(main.app)


def test_sante(client):
    r = client.get("/api/sante").json()
    assert r["ok"] and r["communes_pilotes"] == ["Cocody", "Marcory", "Plateau"]


def test_agent_deepseek_appelle_le_modele(client, monkeypatch):
    faux = FauxDeepSeek()
    monkeypatch.setenv("DEEPSEEK_API_KEY", "test")
    config.conf.cache_clear()
    monkeypatch.setattr(agent, "_client", lambda: faux)
    r = client.post("/api/chat", json={"session_id": "s1", "message": "Un maquis à Marcory avec 2 millions ?"}).json()
    assert r["moteur"].startswith("deepseek")
    assert r["cartes"][0]["type"] == "evaluation" and r["cartes"][0]["commune"] == "Marcory"
    assert "/100" in r["texte"]
    premier = faux.appels[0]
    assert premier["messages"][0]["role"] == "system" and "Akissi" in premier["messages"][0]["content"]
    assert {t["function"]["name"] for t in premier["tools"]} >= {"evaluer_activite", "recommander_activites", "prevoir_frequentation"}
    assert premier["extra_body"] == {"thinking": {"type": "disabled"}}
    # le 2e appel contient le résultat de l'outil, rattaché au bon identifiant
    assert any(m.get("tool_call_id") == "c1" for m in faux.appels[1]["messages"])


def test_mode_vocal_change_le_prompt():
    assert "LUE À VOIX HAUTE" in agent.system_prompt(True)
    assert "LUE À VOIX HAUTE" not in agent.system_prompt(False)


def test_commune_hors_pilote(client):
    from agent import outils
    r, carte = outils.executer("evaluer_activite", {"commune": "Abobo", "activite": "maquis"})
    assert "erreur" in r and carte is None


def test_note_vocale_simulation(client, monkeypatch, tmp_path):
    monkeypatch.setenv("STT_FR", "simulation")
    monkeypatch.setenv("TTS_FR", "aucun")
    config.conf.cache_clear()
    r = client.post("/api/voix", data={"langue": "fr", "session_id": "v1", "reponse_vocale": "true"},
                    files={"audio": ("note.m4a", io.BytesIO(b"\x00" * 2000), "audio/m4a")}).json()
    assert r["transcription"].startswith("Je veux ouvrir un maquis")
    assert r["cartes"] and r["cartes"][0]["commune"] == "Marcory"
    assert any("synthèse" in a or "vocale" in a for a in r["avertissements"])   # TTS désactivé → réponse écrite


def test_note_vocale_baoule_non_configuree(client, monkeypatch):
    monkeypatch.delenv("STT_BCI", raising=False)
    config.conf.cache_clear()
    r = client.post("/api/voix", data={"langue": "bci"}, files={"audio": ("n.m4a", io.BytesIO(b"\x00" * 100), "audio/m4a")})
    assert r.status_code == 422 and "baoulé" in r.json()["detail"]


def test_audio_chemin_protege(client):
    assert client.get("/api/audio/..%2Fconfig.py").status_code == 404
    assert client.get("/api/audio/abc.mp3").status_code == 404


# ------------------------------------------------------------------ bambara local (modèles simulés)
def test_bambara_chaine_complete_locale(client, monkeypatch):
    """Note vocale bambara → transcription locale → traduction → agent → traduction → voix bambara."""
    from voix import local_bambara as bm
    import main
    monkeypatch.setenv("PRECHARGER_BAMBARA", "0")
    monkeypatch.delenv("DEEPSEEK_API_KEY", raising=False)
    config.conf.cache_clear()
    appels = []
    monkeypatch.setattr(bm, "stt_nemo", lambda p: appels.append("stt") or "n b'a fɛ ka maquis da Marcory")
    monkeypatch.setattr(bm, "traduire_nllb", lambda t, s, c: appels.append(f"{s}>{c}") or
                        ("Je veux ouvrir un maquis à Marcory avec deux millions." if c == "fr" else "[bm] " + t[:20]))

    def faux_tts(texte):
        f = main.DOSSIER_AUDIO / "0123456789abcdef0123456789abcdef.wav"
        f.write_bytes(b"RIFF")
        appels.append("tts")
        return f
    monkeypatch.setattr(bm, "tts_mms", faux_tts)
    r = client.post("/api/voix", data={"langue": "bm", "reponse_vocale": "true"},
                    files={"audio": ("n.m4a", io.BytesIO(b"\x00" * 100), "audio/m4a")}).json()
    assert appels == ["stt", "bm>fr", "fr>bm", "tts"]
    assert r["langue"] == "bm" and r["texte"].startswith("[bm]") and r["audio_url"].endswith(".wav")
    assert "maquis" in r["transcription_fr"] and not r["avertissements"]


def test_bambara_modele_absent_message_clair(client, monkeypatch, tmp_path):
    from voix import local_bambara as bm
    monkeypatch.setattr(bm, "DOSSIER_MODELES", tmp_path)
    monkeypatch.setattr(bm, "_cache", {})
    r = client.post("/api/chat", json={"message": "Bonjour", "langue": "bm"}).json()
    assert r["langue"] == "fr"                                    # repli en français
    assert any("telecharger_modeles_bambara" in a for a in r["avertissements"])


def test_decoupage_phrases():
    from voix.local_bambara import _phrases
    assert _phrases("Un. Deux ! Trois ?", maxi=8) == ["Un.", "Deux !", "Trois ?"]
    assert _phrases("Un. Deux.") == ["Un. Deux."]
