"""Agent conversationnel : DeepSeek + appels d'outils (modèle prédictif).

Boucle : message utilisateur → DeepSeek → (appels d'outils → résultats → DeepSeek)* → réponse.
Sans clé DEEPSEEK_API_KEY, un mode « démo » à règles prend le relais pour que l'application reste
utilisable hors ligne (il appelle les mêmes outils et rédige des réponses types).
"""
from __future__ import annotations

import json
import re
import time
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

from config import ICI, get
from modele import charger_modele
from agent import outils

MAX_TOURS_OUTILS = 4
MAX_MESSAGES = 30
JOURS_FR = ["lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche"]
MOIS_FR = ["janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août", "septembre", "octobre", "novembre", "décembre"]


@dataclass
class Session:
    messages: list = field(default_factory=list)
    commune: str | None = None
    etat_demo: dict = field(default_factory=dict)
    maj: float = field(default_factory=time.time)


@dataclass
class Reponse:
    texte: str
    cartes: list = field(default_factory=list)
    outils: list = field(default_factory=list)
    moteur: str = "demo"


SESSIONS: dict[str, Session] = {}


def system_prompt(mode_vocal: bool) -> str:
    m = charger_modele()
    gabarit = (ICI / "prompts" / "system_prompt.md").read_text(encoding="utf-8")
    d = date.today()
    etat = ("Le modèle utilisé est PROVISOIRE (règles explicables sur données simulées), en attendant le modèle "
            "prédictif de l'équipe : dis-le simplement, sans détailler." if m.provisoire else
            "Le modèle utilisé est le modèle prédictif de l'équipe ; ses données d'entraînement restent à valider sur le terrain.")
    vocal = ("- La réponse sera LUE À VOIX HAUTE : aucune mise en forme (pas de listes, d'astérisques, d'émojis ni de "
             "symboles), 60 mots au maximum, des nombres arrondis et faciles à dire.") if mode_vocal else \
            "- Tu peux utiliser des retours à la ligne et, au besoin, une courte liste à puces (3 éléments au plus). Pas de tableau."
    return gabarit.format(communes=", ".join(c["commune"] for c in m.communes()),
                          date=f"{JOURS_FR[d.weekday()]} {d.day} {MOIS_FR[d.month - 1]} {d.year}",
                          consignes_mode=vocal, etat_modele=etat)


def _session(session_id: str) -> Session:
    s = SESSIONS.setdefault(session_id, Session())
    s.maj = time.time()
    for k in [k for k, v in SESSIONS.items() if time.time() - v.maj > 6 * 3600]:   # purge des sessions inactives
        SESSIONS.pop(k, None)
    return s


def reinitialiser(session_id: str) -> None:
    SESSIONS.pop(session_id, None)


def repondre(session_id: str, message_fr: str, commune: str | None = None, mode_vocal: bool = False) -> Reponse:
    s = _session(session_id)
    if commune:
        s.commune = commune
    if get("DEEPSEEK_API_KEY"):
        return _repondre_deepseek(s, message_fr, mode_vocal)
    return _repondre_demo(s, message_fr)


# =========================================================================== DeepSeek
def _client():
    from openai import OpenAI
    return OpenAI(api_key=get("DEEPSEEK_API_KEY"), base_url=get("DEEPSEEK_BASE_URL", "https://api.deepseek.com"),
                  timeout=float(get("DEEPSEEK_TIMEOUT", "60")))


def _repondre_deepseek(s: Session, message: str, mode_vocal: bool) -> Reponse:
    contexte = f"[Contexte application : commune choisie = {s.commune}]\n" if s.commune else ""
    s.messages.append({"role": "user", "content": contexte + message})
    s.messages = s.messages[-MAX_MESSAGES:]
    while s.messages and s.messages[0]["role"] == "tool":          # ne jamais commencer par un résultat d'outil orphelin
        s.messages.pop(0)
    client = _client()
    modele = get("DEEPSEEK_MODEL", "deepseek-v4-flash")
    extra = {"thinking": {"type": get("DEEPSEEK_THINKING", "disabled")}} if get("DEEPSEEK_THINKING", "disabled") != "omit" else None
    cartes, appels = [], []
    for _ in range(MAX_TOURS_OUTILS + 1):
        rep = client.chat.completions.create(
            model=modele, temperature=float(get("DEEPSEEK_TEMPERATURE", "0.4")), max_tokens=700,
            messages=[{"role": "system", "content": system_prompt(mode_vocal)}] + s.messages,
            tools=outils.definitions(), **({"extra_body": extra} if extra else {}))
        msg = rep.choices[0].message
        if not msg.tool_calls:
            texte = (msg.content or "").strip()
            s.messages.append({"role": "assistant", "content": texte})
            return Reponse(texte=texte, cartes=cartes, outils=appels, moteur=f"deepseek:{modele}")
        s.messages.append({"role": "assistant", "content": msg.content or "",
                           "tool_calls": [{"id": t.id, "type": "function",
                                           "function": {"name": t.function.name, "arguments": t.function.arguments}}
                                          for t in msg.tool_calls]})
        for t in msg.tool_calls:
            try:
                args = json.loads(t.function.arguments or "{}")
            except json.JSONDecodeError:
                args = {}
            resultat, carte = outils.executer(t.function.name, args)
            appels.append({"outil": t.function.name, "arguments": args})
            if carte:
                cartes.append(carte)
            s.messages.append({"role": "tool", "tool_call_id": t.id, "content": outils.resultat_json(resultat)})
    texte = "Je n'ai pas réussi à terminer l'analyse. Pouvez-vous reformuler votre question ?"
    s.messages.append({"role": "assistant", "content": texte})
    return Reponse(texte=texte, cartes=cartes, outils=appels, moteur=f"deepseek:{modele}")


# =========================================================================== mode démo (sans clé)
def _montant(txt: str) -> int | None:
    t = txt.lower().replace(" ", " ").replace("\xa0", " ")
    m = re.search(r"(\d+(?:[.,]\d+)?)\s*(millions?|million|m\b)", t)
    if m:
        return int(float(m.group(1).replace(",", ".")) * 1_000_000)
    m = re.search(r"(\d{1,3}(?:[ .]\d{3})+|\d{4,})\s*(?:f|fcfa|francs?|cfa)?", t)
    if m:
        return int(re.sub(r"[ .]", "", m.group(1)))
    return None


def _emplacement(txt: str) -> str | None:
    t = txt.lower()
    regles = [(r"\bmarch[ée]s?\b", "marche"), (r"\bgares?\b", "gare"), (r"\bbureaux?\b", "bureaux"),
              (r"\b(bord de (la )?route|carrefour|grande voie)\b", "bord_de_route"),
              (r"\b(quartier|r[ée]sidentiel|cit[ée])\b", "residentiel")]
    for motif, code in regles:
        if re.search(motif, t):
            return code
    return None


def _repondre_demo(s: Session, message: str) -> Reponse:
    m = charger_modele()
    st = s.etat_demo
    t = message.lower()
    for c in (x["commune"] for x in m.communes()):
        if c.lower() in t:
            s.commune = c
    activite_ici = None
    try:
        activite_ici = m._activite(message)  # type: ignore[attr-defined]
        st["activite"] = activite_ici
    except (ValueError, AttributeError):
        pass
    st["budget"] = _montant(message) or st.get("budget")
    st["emplacement"] = _emplacement(message) or st.get("emplacement")
    cartes, appels = [], []
    rep = Reponse(texte="", moteur="demo")

    def appel(nom, **a):
        r, c = outils.executer(nom, {k: v for k, v in a.items() if v is not None})
        appels.append({"outil": nom, "arguments": a})
        if c:
            cartes.append(c)
        return r

    if not s.commune:
        pilotes = [x["commune"] for x in m.communes()]
        liste = ", ".join(pilotes)
        hors = next((c for c in getattr(m, "toutes", {}) if c.lower() in t and c not in pilotes), None)
        if hors:                                   # commune connue des données Flux Vision mais pas encore couverte par le conseiller
            rep.texte = (f"{hors} n'est pas encore couverte : pour l'instant je conseille seulement à {liste}. "
                         f"Dans laquelle voulez-vous vous installer ?")
        elif st.get("salue"):
            rep.texte = f"Dans quelle commune voulez-vous vous installer : {liste} ?"
        else:
            rep.texte = f"Bonjour, je suis Akissi, votre conseiller commerce. Dans quelle commune voulez-vous vous installer : {liste} ?"
        st["salue"] = True
    elif any(k in t for k in ("jour", "fête", "fete", "semaine", "fréquent", "frequent", "monde", "noël", "noel")) and not activite_ici:
        r = appel("prevoir_frequentation", commune=s.commune, jours=7)
        evts = ", ".join(f"{e['evenement']} le {e['date'][8:10]}/{e['date'][5:7]}" for e in r["evenements_a_venir"][:2])
        rep.texte = (f"À {s.commune}, les jours les plus fréquentés sont le {r['jours_les_plus_frequentes'][0]} et le "
                     f"{r['jours_les_plus_frequentes'][1]}. En fin de mois, du 25 au 3, l'activité monte d'environ "
                     f"{r['effet_fin_de_mois_pct']} %. " + (f"À venir : {evts}. Pendant les grandes fêtes, Abidjan se vide en partie." if evts else ""))
    elif not st.get("activite") or any(k in t for k in ("quelle activité", "quelle activite", "idée", "idee", "conseill", "recommand")):
        r = appel("recommander_activites", commune=s.commune, budget_fcfa=st.get("budget"), emplacement=st.get("emplacement"), nombre=3)
        top = r["classement"]
        rep.texte = (f"À {s.commune}, les activités qui ressortent le mieux sont : "
                     + " ; ".join(f"{x['activite']} ({x['score']:.0f}/100)" for x in top)
                     + f". {top[0]['raison_principale']} Quelle activité vous intéresse ? Indiquez aussi votre budget de départ.")
    else:
        r = appel("evaluer_activite", commune=s.commune, activite=st["activite"], budget_fcfa=st.get("budget"),
                  emplacement=st.get("emplacement"))
        if "erreur" in r:
            rep.texte = r["erreur"]
        else:
            debut = {"favorable": "Bonne nouvelle :", "mitige": "C'est possible, mais il faut bien préparer :",
                     "risque": "Attention :"}[r["verdict"]]
            raisons = " ".join(f["explication"] for f in r["facteurs"][:2])
            rep.texte = (f"{debut} {r['activite_libelle'].lower()} à {r['commune']} obtient {r['score']:.0f}/100. {raisons} "
                         f"Jours forts : {r['previsions']['jours_forts'][0]} et {r['previsions']['jours_forts'][1]}. "
                         f"Conseil : {r['conseils'][0]}")
            if r["verdict"] != "favorable":
                alt = appel("recommander_activites", commune=r["commune"], budget_fcfa=st.get("budget"), nombre=2)
                autres = [x["activite"] for x in alt["classement"] if x["activite"] != r["activite_libelle"]]
                if autres:
                    rep.texte += f" Vous pourriez aussi regarder : {', '.join(a.lower() for a in autres[:2])}."
            if not st.get("dit_provisoire"):
                rep.texte += " (Avis indicatif : modèle provisoire et données simulées.)"
                st["dit_provisoire"] = True
    rep.cartes, rep.outils = cartes, appels
    return rep
