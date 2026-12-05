import React, { useEffect, useRef, useState } from "react";
import { useApi, qs, fmt } from "../api.js";
import { Card, State } from "../ui.jsx";

const ORANGE = "#FF7900";
const JOURS = ["dimanche", "lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi"];
const INITIALES = ["D", "L", "M", "M", "J", "V", "S"];
const CODE_LANGUE = { Français: "fr", Dioula: "bm", Baoulé: "bci" };
const PILOTES = ["Cocody", "Marcory", "Plateau"];

const FR = { titre: "Mon quartier cette semaine", act: "Activité économique", best: "Meilleur jour pour vendre", chosen: "Jour choisi",
  ecouter: "Écouter le résumé", stop: "Arrêter la lecture", vs: "vs mois dernier", people: "personnes attendues", home: "Accueil", week: "Semaine",
  advisor: "Conseiller", change: "Changer de commune", ask: "Posez votre question…", send: "Envoyer" };
const prov = (tag) => ({ ...FR, titre: `[${tag}] ${FR.titre}`, act: `[${tag}] ${FR.act}`, best: `[${tag}] Meilleur jour`, chosen: `[${tag}] Jour choisi`,
  ecouter: `[${tag}] Écouter`, vs: `[${tag}] ${FR.vs}` });
const TXT = { Français: FR, Dioula: prov("DIOULA"), Baoulé: prov("BAOULÉ") };

const dateLabel = (d) => `${JOURS[new Date(d).getUTCDay()]} ${d.slice(8, 10)}/${d.slice(5, 7)}`;
const lire = (cle, defaut) => { try { return localStorage.getItem(cle) || defaut; } catch { return defaut; } };
const ecrire = (cle, v) => { try { localStorage.setItem(cle, v); } catch { /* stockage indisponible */ } };

export default function MaxIt() {
  const [c, setC] = useState("Adjamé"), [lang, setLang] = useState("Français");
  const [tab, setTab] = useState("home"), [sel, setSel] = useState(null);
  const [choix, setChoix] = useState(false), [parle, setParle] = useState(false), [note, setNote] = useState("");
  const com = useApi("/api/flux/communes?jour=2026-09-15");
  const m = useApi("/api/flux/maxit?" + qs({ commune: c }));
  const T = TXT[lang];

  useEffect(() => { setSel(null); setNote(""); window.speechSynthesis?.cancel(); setParle(false); }, [c]);
  useEffect(() => () => window.speechSynthesis?.cancel(), []);

  return (
    <div className="grid g2">
      <Card title="Restitution mobile-first pour les commerçants" sub="Maquette Max it interactive : tout se manipule directement sur l'écran du téléphone">
        <ul className="muted" style={{ lineHeight: 1.8, paddingLeft: 18 }}>
          <li><b>Commune</b> : touche le nom en haut du téléphone pour en changer.</li>
          <li><b>Langue</b> : bascule Français, Dioula ou Baoulé sur l'écran.</li>
          <li><b>Jour</b> : touche une barre du graphique, ou l'onglet Semaine, pour voir la fréquentation attendue de ce jour.</li>
          <li><b>Écouter</b> : lit le résumé à voix haute (voix du navigateur, en français).</li>
          <li><b>Conseiller</b> : pose une question à Konan, l'assistant Max it (nécessite le service <code>maxit/backend</code> sur le port 8001).</li>
        </ul>
        <p className="muted">Les intitulés en dioula et baoulé sont provisoires : à faire traduire et valider par des locuteurs natifs. Accès aussi prévu par USSD (code à définir).</p>
      </Card>
      <State s={m}>{m.data && m.data.prochains.length > 0 && (
        <Telephone T={T} c={c} setC={setC} lang={lang} setLang={setLang} tab={tab} setTab={setTab} sel={sel} setSel={setSel}
          choix={choix} setChoix={setChoix} parle={parle} setParle={setParle} note={note} setNote={setNote}
          communes={(com.data || []).map((x) => x.commune).sort()} d={m.data} />
      )}</State>
    </div>
  );
}

function Telephone({ T, c, setC, lang, setLang, tab, setTab, sel, setSel, choix, setChoix, parle, setParle, note, setNote, communes, d }) {
  const p = d.prochains, vals = p.map((x) => x.prevu), mn = Math.min(...vals), mx = Math.max(...vals);
  const best = vals.indexOf(mx), i = sel != null && sel < p.length ? sel : best;
  const delta = d.iae_now - d.iae_prev;
  const haut = (v) => 22 + 56 * (v - mn) / (mx - mn + 1);

  const ecouter = () => {
    const s = window.speechSynthesis;
    if (!s) { setNote("Lecture vocale indisponible sur ce navigateur."); return; }
    if (parle) { s.cancel(); setParle(false); return; }
    const texte = `${c}. Activité économique ${fmt(d.iae_now, 0)}, en ${delta >= 0 ? "hausse" : "baisse"} de ${fmt(Math.abs(delta), 0)} points. `
      + `${i === best ? "Meilleur jour" : "Jour choisi"} : ${dateLabel(p[i].date)}, ${fmt(vals[i] / 1000)} mille personnes attendues.`;
    const u = new SpeechSynthesisUtterance(texte);
    u.lang = "fr-FR"; u.onend = () => setParle(false); u.onerror = () => setParle(false);
    s.cancel(); s.speak(u); setParle(true);
    setNote(lang === "Français" ? "" : "La voix est en français : le dioula et le baoulé arriveront avec le service vocal Max it.");
  };

  const carte = { border: "1px solid #eee", borderRadius: 14, padding: 12, marginBottom: 10 };
  const pastille = (on) => ({ border: 0, cursor: "pointer", borderRadius: 14, padding: "4px 9px", fontSize: 11, fontWeight: 700,
    background: on ? ORANGE : "rgba(255,255,255,.18)", color: on ? "#000" : "#fff" });
  return (
    <div style={{ display: "flex", justifyContent: "center" }}>
      <div style={{ width: 320, height: 660, borderRadius: 40, background: "#111", padding: 12, boxShadow: "0 8px 30px rgba(0,0,0,.25)" }}>
        <div style={{ position: "relative", background: "#fff", color: "#111", width: "100%", height: "100%", borderRadius: 30, overflow: "hidden", display: "flex", flexDirection: "column" }}>
          <div style={{ background: "#000", color: "#fff", padding: "16px 16px 12px" }}>
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
              <span style={{ fontSize: 12, opacity: .7 }}>Max it · Pro</span>
              <span style={{ display: "flex", gap: 4 }}>{["Français", "Dioula", "Baoulé"].map((l) => (
                <button key={l} onClick={() => setLang(l)} style={pastille(l === lang)}>{l === "Français" ? "FR" : l}</button>))}</span>
            </div>
            <div style={{ fontSize: 18, fontWeight: 700, marginTop: 6 }}>{T.titre}</div>
            <button onClick={() => setChoix(true)} title={T.change} style={{ border: 0, background: "none", padding: 0, cursor: "pointer", fontSize: 14, fontWeight: 600, color: ORANGE }}>
              {c} ▾
            </button>
          </div>

          <div style={{ flex: 1, overflowY: "auto", padding: 14 }}>
            {tab === "home" && (
              <>
                <div style={carte}>
                  <div style={{ fontSize: 12, color: "#666" }}>{T.act}</div><div style={{ fontSize: 30, fontWeight: 700 }}>{fmt(d.iae_now, 0)}</div>
                  <div style={{ fontSize: 12, color: delta >= 0 ? "#2E7D32" : "#C62828" }}>{delta >= 0 ? "▲" : "▼"} {fmt(Math.abs(delta), 0)} pts {T.vs}</div>
                </div>
                <div style={carte}>
                  <div style={{ fontSize: 12, color: "#666" }}>{i === best ? T.best : T.chosen}</div>
                  <div style={{ fontSize: 20, fontWeight: 700, textTransform: "capitalize" }}>{dateLabel(p[i].date)}</div>
                  <div style={{ fontSize: 12, color: "#666" }}>{fmt(vals[i] / 1000)} k {T.people}</div>
                </div>
                <div style={{ display: "flex", gap: 6, height: 92, alignItems: "flex-end", marginBottom: 4 }}>
                  {p.map((x, k) => (
                    <button key={x.date} onClick={() => setSel(k)} aria-label={dateLabel(x.date)} title={`${dateLabel(x.date)} · ${fmt(x.prevu / 1000)} k`}
                      style={{ flex: 1, height: haut(x.prevu), border: k === i ? "2px solid #000" : "2px solid transparent", cursor: "pointer", padding: 0,
                        background: k === best ? ORANGE : "#FFD1A6", opacity: k === i ? 1 : .8, borderRadius: 5, transition: "height .2s, opacity .2s" }} />
                  ))}
                </div>
                <div style={{ display: "flex", gap: 6, marginBottom: 12 }}>
                  {p.map((x, k) => <span key={x.date} style={{ flex: 1, textAlign: "center", fontSize: 10, color: k === i ? "#000" : "#999", fontWeight: k === i ? 700 : 400 }}>{INITIALES[new Date(x.date).getUTCDay()]}</span>)}
                </div>
                <button onClick={ecouter} style={{ width: "100%", border: 0, cursor: "pointer", background: ORANGE, color: "#000", borderRadius: 24, padding: 12, fontWeight: 700, fontSize: 14 }}>
                  🔊 {parle ? T.stop : T.ecouter}
                </button>
                {note && <div style={{ fontSize: 11, color: "#B26A00", marginTop: 8, textAlign: "center" }}>{note}</div>}
                <div style={{ textAlign: "center", fontSize: 11, color: "#888", marginTop: 10 }}>Aussi disponible par USSD · données agrégées</div>
              </>
            )}

            {tab === "week" && p.map((x, k) => (
              <button key={x.date} onClick={() => { setSel(k); setTab("home"); }} style={{ display: "block", width: "100%", textAlign: "left", cursor: "pointer",
                border: k === i ? "2px solid #000" : "1px solid #eee", borderRadius: 14, padding: "10px 12px", marginBottom: 8, background: "#fff", color: "#111" }}>
                <div style={{ display: "flex", justifyContent: "space-between", fontSize: 13 }}>
                  <b style={{ textTransform: "capitalize" }}>{dateLabel(x.date)}</b><span>{fmt(x.prevu / 1000)} k</span>
                </div>
                <div style={{ height: 6, borderRadius: 3, background: "#f1f1f1", marginTop: 6 }}>
                  <div style={{ height: 6, borderRadius: 3, width: `${100 * x.prevu / mx}%`, background: k === best ? ORANGE : "#FFD1A6" }} />
                </div>
                {k === best && <div style={{ fontSize: 11, color: ORANGE, marginTop: 4, fontWeight: 700 }}>{T.best}</div>}
              </button>
            ))}

            {tab === "advisor" && <Conseiller T={T} lang={lang} c={c} />}
          </div>

          <div style={{ display: "flex", borderTop: "1px solid #eee", background: "#fff" }}>
            {[["home", "⌂", T.home], ["week", "▦", T.week], ["advisor", "✦", T.advisor]].map(([k, ic, l]) => (
              <button key={k} onClick={() => setTab(k)} style={{ flex: 1, border: 0, background: "none", cursor: "pointer", padding: "8px 0 10px", fontSize: 11,
                color: tab === k ? ORANGE : "#888", fontWeight: tab === k ? 700 : 400 }}>
                <div style={{ fontSize: 17 }}>{ic}</div>{l}
              </button>
            ))}
          </div>

          {choix && (
            <div style={{ position: "absolute", inset: 0, background: "rgba(0,0,0,.55)", display: "flex", alignItems: "flex-end" }} onClick={() => setChoix(false)}>
              <div style={{ background: "#fff", width: "100%", maxHeight: "70%", overflowY: "auto", borderRadius: "20px 20px 0 0", padding: 14 }} onClick={(e) => e.stopPropagation()}>
                <div style={{ fontWeight: 700, marginBottom: 8 }}>{T.change}</div>
                {communes.map((x) => (
                  <button key={x} onClick={() => { setC(x); setChoix(false); }} style={{ display: "block", width: "100%", textAlign: "left", border: 0, cursor: "pointer",
                    padding: "10px 6px", borderBottom: "1px solid #f1f1f1", background: x === c ? "#FFF1E5" : "#fff", color: "#111", fontWeight: x === c ? 700 : 400 }}>{x}</button>
                ))}
              </div>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}

function Conseiller({ T, lang, c }) {
  const [serveur, setServeur] = useState(() => lire("maxit_serveur", "http://localhost:8001"));
  const [msgs, setMsgs] = useState([{ de: "k", t: "Bonjour, je suis Konan. Quelle activité voulez-vous lancer, et dans quelle commune ?" }]);
  const [txt, setTxt] = useState(""), [occupe, setOccupe] = useState(false), [session, setSession] = useState(null);
  const fin = useRef(null);
  useEffect(() => { fin.current?.scrollIntoView?.({ block: "end" }); }, [msgs, occupe]);

  const envoyer = async () => {
    const message = txt.trim();
    if (!message || occupe) return;
    setTxt(""); setOccupe(true); setMsgs((l) => [...l, { de: "u", t: message }]);
    const stop = new AbortController(), minuteur = setTimeout(() => stop.abort(), 90000);
    try {
      const r = await fetch(`${serveur.replace(/\/+$/, "")}/api/chat`, {
        method: "POST", headers: { "Content-Type": "application/json" }, signal: stop.signal,
        body: JSON.stringify({ session_id: session, message, langue: CODE_LANGUE[lang], commune: PILOTES.includes(c) ? c : null, reponse_vocale: false }),
      });
      const j = await r.json().catch(() => ({}));
      if (!r.ok) throw new Error(j.detail || `Erreur ${r.status}`);
      setSession(j.session_id);
      const ev = (j.cartes || []).find((x) => x.type === "evaluation");
      setMsgs((l) => [...l, { de: "k", t: j.texte, carte: ev, av: j.avertissements }]);
    } catch (e) {
      setMsgs((l) => [...l, { de: "k", t: `Conseiller injoignable (${serveur}). Lance le service Max it (port 8001), puis réessaie.`, erreur: String(e.message || e) }]);
    } finally { clearTimeout(minuteur); setOccupe(false); }
  };

  return (
    <div style={{ display: "flex", flexDirection: "column", height: "100%" }}>
      <label style={{ fontSize: 10, color: "#888" }}>Service Max it
        <input value={serveur} onChange={(e) => { setServeur(e.target.value); ecrire("maxit_serveur", e.target.value); }}
          style={{ display: "block", width: "100%", boxSizing: "border-box", fontSize: 11, padding: "3px 6px", border: "1px solid #ddd", borderRadius: 6, marginBottom: 8 }} />
      </label>
      <div style={{ flex: 1 }}>
        {msgs.map((m, k) => (
          <div key={k} style={{ display: "flex", justifyContent: m.de === "u" ? "flex-end" : "flex-start", marginBottom: 8 }}>
            <div style={{ maxWidth: "85%", padding: "8px 11px", borderRadius: 14, fontSize: 13, lineHeight: 1.4, whiteSpace: "pre-wrap",
              background: m.de === "u" ? ORANGE : m.erreur ? "#FDECEA" : "#F2F2F2", color: "#111" }}>
              {m.t}
              {m.carte && (
                <div style={{ marginTop: 6, padding: 8, background: "#fff", borderRadius: 10, border: "1px solid #eee", fontSize: 12 }}>
                  <b>{m.carte.activite_libelle}</b> · {m.carte.commune}<br />Score {fmt(m.carte.score, 0)}/100 · {m.carte.verdict_libelle}
                </div>
              )}
              {(m.av || []).map((a, n) => <div key={n} style={{ fontSize: 11, color: "#B26A00", marginTop: 4 }}>{a}</div>)}
            </div>
          </div>
        ))}
        {occupe && <div style={{ fontSize: 12, color: "#888" }}>Konan réfléchit…</div>}
        <div ref={fin} />
      </div>
      <form onSubmit={(e) => { e.preventDefault(); envoyer(); }} style={{ display: "flex", gap: 6, marginTop: 8 }}>
        <input value={txt} onChange={(e) => setTxt(e.target.value)} placeholder={T.ask}
          style={{ flex: 1, minWidth: 0, fontSize: 13, padding: "8px 10px", border: "1px solid #ddd", borderRadius: 18 }} />
        <button type="submit" disabled={occupe || !txt.trim()} style={{ border: 0, borderRadius: 18, padding: "0 14px", background: ORANGE, fontWeight: 700, cursor: "pointer", opacity: occupe || !txt.trim() ? .5 : 1 }}>{T.send}</button>
      </form>
    </div>
  );
}
