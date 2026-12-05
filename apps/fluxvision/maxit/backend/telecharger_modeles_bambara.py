"""Télécharge les modèles bambara dans backend/modeles_locaux/ pour un fonctionnement 100 % local.

    python telecharger_modeles_bambara.py            # reconnaissance + traduction + synthèse MMS (~3 Go)
    python telecharger_modeles_bambara.py --maliba   # + voix MALIBA-AI (≈2 Go de plus, GPU conseillé)
    python telecharger_modeles_bambara.py --verifier # vérifie seulement ce qui est déjà présent

Les trois modèles par défaut sont en accès libre : aucun compte n'est nécessaire (appuyez sur Entrée
quand le jeton est demandé). Seule l'option --maliba exige d'accepter les conditions sur
https://huggingface.co/MALIBA-AI/bambara-tts et un jeton en lecture (https://huggingface.co/settings/tokens).
Le jeton est demandé au clavier (ou lu dans HF_TOKEN) et n'est jamais enregistré par ce script.
"""
from __future__ import annotations

import argparse
import getpass
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from voix.local_bambara import DOSSIER_MODELES, MODELES, dossier_local  # noqa: E402

A_TELECHARGER = [
    # (dépôt, accès conditionnel ?, fichiers utiles)
    (MODELES["stt"], False, ["*.nemo", "*.json", "*.md"]),
    (MODELES["trad"], False, ["*.json", "*.safetensors", "*.model", "*.txt", "*.md"]),
    (MODELES["tts"], False, ["*.json", "*.safetensors", "*.txt", "*.md"]),
]


def taille(p: Path) -> str:
    o = sum(f.stat().st_size for f in p.rglob("*") if f.is_file())
    return f"{o / 1e9:.2f} Go" if o > 1e9 else f"{o / 1e6:.0f} Mo"


def present(depot: str) -> bool:
    d = dossier_local(depot)
    return d.exists() and any(any(d.glob(m)) for m in ("*.nemo", "*.safetensors", "pytorch_model*.bin"))


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--maliba", action="store_true", help="télécharger aussi la voix MALIBA-AI (GPU conseillé)")
    ap.add_argument("--verifier", action="store_true", help="ne rien télécharger, seulement vérifier")
    ap.add_argument("--forcer", action="store_true", help="re-télécharger même si déjà présent")
    a = ap.parse_args()

    DOSSIER_MODELES.mkdir(exist_ok=True)
    if a.verifier:
        ok = True
        for depot, _, _ in A_TELECHARGER:
            d = dossier_local(depot)
            etat = f"OK ({taille(d)})" if present(depot) else "ABSENT"
            ok &= present(depot)
            print(f"  {depot:45s} {etat}")
        return 0 if ok else 1

    try:
        from huggingface_hub import snapshot_download
        from huggingface_hub.utils import GatedRepoError, RepositoryNotFoundError
    except ImportError:
        print("Installez d'abord les dépendances : pip install -r requirements-bambara.txt")
        return 1

    jeton = os.environ.get("HF_TOKEN") or getpass.getpass(
        "Jeton Hugging Face (inutile sauf option --maliba) — saisie masquée, Entrée pour ignorer : ").strip() or None
    erreurs = 0
    for depot, conditionnel, motifs in A_TELECHARGER:
        cible = dossier_local(depot)
        if present(depot) and not a.forcer:
            print(f"[déjà là] {depot} → {cible} ({taille(cible)})")
            continue
        print(f"[téléchargement] {depot} → {cible}")
        try:
            snapshot_download(depot, local_dir=str(cible), allow_patterns=motifs, token=jeton,
                              ignore_patterns=["checkpoint-*", "checkpoint-*/*", "trainer_state.json", "*.pt", "*.pth"])
            print(f"   terminé ({taille(cible)})")
        except (GatedRepoError, RepositoryNotFoundError):
            erreurs += 1
            print(f"   ACCÈS REFUSÉ. Acceptez les conditions sur https://huggingface.co/{depot} puis relancez avec un jeton valide."
                  if conditionnel else f"   Dépôt introuvable ou retiré : {depot}. Choisissez-en un autre dans backend/.env "
                  "(ex. BM_TRAD_DEPOT=facebook/nllb-200-distilled-600M).")
        except Exception as e:  # noqa: BLE001
            erreurs += 1
            print(f"   ÉCHEC : {type(e).__name__}: {e}")

    if a.maliba:
        print("[téléchargement] MALIBA-AI/bambara-tts (cache Hugging Face, utilisé par le SDK maliba_ai)")
        try:
            if jeton:
                os.environ["HF_TOKEN"] = jeton            # pour ce processus uniquement
            from maliba_ai.tts import BambaraTTSInference
            BambaraTTSInference()                         # télécharge et met en cache au premier appel
            print("   terminé — mettez TTS_BM=maliba dans backend/.env pour l'utiliser")
        except ImportError:
            erreurs += 1
            print("   SDK absent : pip install maliba_ai")
        except Exception as e:  # noqa: BLE001
            erreurs += 1
            print(f"   ÉCHEC : {type(e).__name__}: {e} (conditions acceptées sur huggingface.co/MALIBA-AI/bambara-tts ?)")

    print()
    print("Tout est prêt : relancez le backend, puis choisissez « Bambara » dans l'application."
          if not erreurs else f"{erreurs} téléchargement(s) en échec : voir les messages ci-dessus.")
    return 1 if erreurs else 0


if __name__ == "__main__":
    sys.exit(main())
