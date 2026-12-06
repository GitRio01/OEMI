import React, { useEffect, useMemo, useState } from "react";
import { ResponsiveContainer, ComposedChart, Line, Area, XAxis, YAxis, Tooltip, CartesianGrid, Legend, BarChart, Bar, Cell, LabelList } from "recharts";
import { useApi, qs, fmt, fcfa, pct, day } from "../api.js";
import { Card, Kpi, State, Select, Table, Synth, Slider, Chip, toCsv, itlColor, Icon } from "../ui.jsx";
import Map from "../Map.jsx";

const ORANGE = "#FF7900", BLUE = "#2E86C1", GREY = "#9AA0AA";
const ramp = (x) => { const a = [255, 226, 199], b = [179, 71, 0]; x = Math.max(0, Math.min(1, x || 0));
  return `rgb(${a.map((c, i) => Math.round(c + (b[i] - c) * x)).join(",")})`; };
const MOIS = ["janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août", "septembre", "octobre", "novembre", "décembre"];
const JOURS = ["dimanche", "lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi"];
const dateFr = (s) => { const d = new Date(s + "T00:00:00Z"); return `${JOURS[d.getUTCDay()]} ${d.getUTCDate()} ${MOIS[d.getUTCMonth()]} ${d.getUTCFullYear()}`; };
const TABS = [["urb", "Mode urbain — ITL"], ["rur", "Mode rural — IPS"], ["mod", "Modèles & évaluation"], ["don", "Données & limites"]];

export default function Liquidity() {
  const [tab, setTab] = useState("urb");
  return (
    <>
      <div className="page-h"><h1>Liquidité Orange Money prédictive</h1><p className="muted">Anticiper les ruptures de cash en ville (ITL) et les besoins des saisons agricoles à la campagne (IPS).</p></div>
      <Synth>Données synthétiques : toutes les transactions, flux et ruptures sont simulés et étiquetés comme tels. Aucune donnée Orange réelle ni donnée individuelle.</Synth>
      <div className="tabs">{TABS.map(([k, l]) => <Chip key={k} on={tab === k} onClick={() => setTab(k)}>{l}</Chip>)}</div>
      {tab === "urb" && <Urbain />}
      {tab === "rur" && <Rural />}
      {tab === "mod" && <Modeles />}
      {tab === "don" && <Donnees />}
    </>
  );
}

/* ============================================================ MODE URBAIN */
function Urbain() {
  const dates = useApi("/api/liquidity/urban/dates");
  const [jour, setJour] = useState(""), [h, setH] = useState("1"), [sel, setSel] = useState([]), [seuil, setSeuil] = useState(0.5), [pid, setPid] = useState(null), [km, setKm] = useState(3);
  useEffect(() => { if (dates.data && !jour) { const d = new Date(day(dates.data.min) + "T00:00:00Z"); d.setUTCDate(d.getUTCDate() + 29); setJour(d.toISOString().slice(0, 10)); } }, [dates.data]);
  const j = useApi(jour ? "/api/liquidity/urban/jour?" + qs({ jour, horizon: h }) : null);
  const reco = useApi(jour ? "/api/liquidity/urban/reequilibrage?" + qs({ jour, horizon: h, km, seuil }) : null);
  const zones = useApi(jour ? "/api/liquidity/urban/zones-sous-desservies?" + qs({ jour, horizon: h }) : null);
  const all = j.data?.points || [];
  const communes = useMemo(() => [...new Set(all.map((p) => p.commune))].sort(), [all]);
  const pts = useMemo(() => all.filter((p) => !sel.length || sel.includes(p.commune)), [all, sel]);
  const alert = pts.filter((p) => p.itl >= seuil);
  const cur = pts.find((p) => p.point_id === pid) || pts[0];
  const layers = useMemo(() => [{ type: "circles", data: pts, color: (d) => ramp(d.itl), stroke: "#fff", radius: (d) => 4 + 9 * Math.sqrt(d.prev_cash_out / Math.max(1, ...pts.map((x) => x.prev_cash_out))),
    tip: (d) => `<b>${d.point_id}</b><br>${d.commune} · ${d.type}<br>ITL : ${Math.round(d.itl * 100)} %<br>Cash-out prévu : ${fmt(d.prev_cash_out)} FCFA` }], [pts]);
  const ctx = j.data?.contexte, notes = [];
  if (ctx?.periode_paie) notes.push("période de paie");
  if (ctx?.veille_fete) notes.push("veille de " + ctx.prochaine_fete);
  const eff = cur && j.data ? j.data.familles.map((f) => ({ famille: f.replace("effet_", ""), effet: cur[f] })).sort((a, b) => a.effet - b.effet) : [];

  return (
    <>
      <div className="filters">
        <label className="field"><span>Date cible</span><input type="date" value={jour} min={day(dates.data?.min)} max={day(dates.data?.max)} onChange={(e) => setJour(e.target.value)} /></label>
        <Select label="Horizon" value={h} onChange={setH} options={[1, 2, 3, 4, 5, 6, 7].map((x) => ({ v: String(x), l: "J+" + x }))} />
        <Slider label="Seuil d'alerte ITL" value={seuil} min={0.1} max={0.9} step={0.05} onChange={setSeuil} fmtv={(v) => Math.round(v * 100) + " %"} />
      </div>
      <div className="tabs">{communes.map((c) => <Chip key={c} on={sel.includes(c)} onClick={() => setSel(sel.includes(c) ? sel.filter((x) => x !== c) : [...sel, c])}>{c}</Chip>)}</div>
      <State s={j}>{j.data && cur && (
        <>
          <p className="muted" style={{ marginBottom: 12 }}>Contexte du {dateFr(jour)} : {notes.length ? notes.join(", ") : "journée ordinaire"} · prévision faite {h === "1" ? "la veille" : `${h} jours avant`}.</p>
          <div className="grid g4" style={{ marginBottom: 14 }}>
            <Kpi label="Points en alerte" value={`${alert.length} / ${pts.length}`} tone="bad" />
            <Kpi label="ITL moyen" value={pct(pts.reduce((a, p) => a + p.itl, 0) / pts.length)} tone="blue" />
            <Kpi label="Cash-out prévu (total)" value={fcfa(pts.reduce((a, p) => a + p.prev_cash_out, 0))} />
            <Kpi label="Complément de cash à prévoir" value={fcfa(alert.reduce((a, p) => a + (p.besoin_complement_fcfa || 0), 0))} tone="ok" />
          </div>
          <div className="grid g-map">
            <Card title="Carte des tensions" sub="Couleur = ITL (clair → foncé) · taille = cash-out prévu · clic pour la fiche"><Map layers={layers} height={460} center={[5.345, -4.01]} zoom={11} onPick={(d) => setPid(d.point_id)} /></Card>
            <Card title="Classement des points" sub="ITL décroissant" right={<button className="tab" onClick={() => toCsv(pts, `OEMI_urbain_${jour}_J${h}.csv`)}><Icon nom="telecharger" size={15} /> Exporter (CSV)</button>}>
              <Table rows={pts} max={80} onRow={(r) => setPid(r.point_id)} active={(r) => r.point_id === cur.point_id} cols={[
                { k: "point_id", l: "Point" }, { k: "commune", l: "Commune" }, { k: "itl", l: "ITL", num: true, f: (v) => <span className="pill" style={{ background: itlColor(v), color: v >= 0.25 && v < 0.5 ? "#000" : "#fff" }}>{pct(v)}</span> },
                { k: "prev_cash_out", l: "Cash-out prévu", num: true, f: fmt }, { k: "fonds_caisse_fcfa", l: "Fonds de caisse", num: true, f: fmt }, { k: "besoin_complement_fcfa", l: "Complément", num: true, f: fmt }]} />
            </Card>
          </div>
          <Card title="Fiche explicative d'un point" right={<Select label="Point de vente" value={cur.point_id} onChange={setPid} options={pts.map((p) => p.point_id)} />}>
            <div className="grid g2">
              <div>
                <p><b>{cur.point_id}</b> · {cur.commune} · {cur.type}</p>
                <Kpi label="Probabilité de rupture (ITL)" value={pct(cur.itl)} hint={`${(cur.itl - cur.itl_naive) * 100 >= 0 ? "+" : ""}${fmt((cur.itl - cur.itl_naive) * 100)} pts vs score naïf`} tone="bad" />
                <ul className="muted" style={{ lineHeight: 1.8 }}>
                  <li>Cash-out prévu : <b>{fcfa(cur.prev_cash_out)}</b> (habituel : {fcfa(cur.rmean28)})</li>
                  <li>Fonds de caisse : {fcfa(cur.fonds_caisse_fcfa)} · dépôts attendus : {fcfa(cur.cashin_ref)}</li>
                  <li>Ruptures sur les 28 derniers jours : {pct(cur.taux_rupture28)}</li>
                </ul>
                {cur.itl >= seuil
                  ? <div className="synth">Recommandation : réapprovisionner d'au moins <b>{fcfa(cur.besoin_complement_fcfa)}</b> avant l'ouverture.</div>
                  : <div className="synth" style={{ background: "#E8F5EC", borderColor: "#3A9D5D" }}>Pas d'action nécessaire à cet horizon.</div>}
                <p className="muted">Observé (synthétique) : cash-out {fcfa(cur.cash_out_fcfa)} — {cur.rupture ? "rupture" : "pas de rupture"}.</p>
              </div>
              <div>
                <h3 style={{ marginBottom: 6 }}>Effet de chaque famille de facteurs sur la demande prévue</h3>
                <ResponsiveContainer width="100%" height={300}>
                  <BarChart data={eff} layout="vertical" margin={{ left: 30, right: 40 }}><CartesianGrid strokeDasharray="3 3" stroke="#8884" />
                    <XAxis type="number" unit=" %" /><YAxis type="category" dataKey="famille" width={160} /><Tooltip formatter={(v) => fmt(v, 1) + " %"} />
                    <Bar dataKey="effet">{eff.map((e, i) => <Cell key={i} fill={e.effet > 0 ? ORANGE : BLUE} />)}<LabelList dataKey="effet" position="right" formatter={(v) => (v > 0 ? "+" : "") + Math.round(v) + " %"} /></Bar>
                  </BarChart>
                </ResponsiveContainer>
                <p className="muted">Orange = facteur qui augmente la demande de cash ; bleu = facteur qui la réduit (contributions SHAP du modèle, regroupées par famille).</p>
              </div>
            </div>
          </Card>
          <div className="grid g2">
            <Card title="Rééquilibrage recommandé" sub="Points en tension alimentés par des voisins excédentaires">
              <Slider label="Distance maximale entre points" value={km} min={1} max={6} step={0.5} onChange={setKm} fmtv={(v) => v + " km"} />
              <State s={reco}>{reco.data && (reco.data.length ? (
                <>
                  <Table rows={reco.data} cols={[{ k: "point_en_tension", l: "Point en tension" }, { k: "commune", l: "Commune" }, { k: "itl", l: "ITL", num: true, f: (v) => fmt(v, 2) },
                    { k: "point_donneur", l: "Donneur" }, { k: "distance_km", l: "km", num: true }, { k: "montant_fcfa", l: "Montant", num: true, f: fmt }]} />
                  <p className="muted">{pct(reco.data.filter((r) => r.point_donneur !== "Super-distributeur / banque").length / reco.data.length)} des besoins couverts par un point voisin excédentaire ; le reste par le super-distributeur.</p>
                </>
              ) : <div className="state">Aucun point au-dessus du seuil d'alerte.</div>)}</State>
            </Card>
            <Card title="Zones sous-desservies" sub="Cellules d'environ 1,3 km où tension et demande par point sont les plus élevées : candidates à un nouveau point OM">
              <State s={zones}>{zones.data && <Table rows={zones.data} cols={[{ k: "commune", l: "Commune" }, { k: "nb_points", l: "Points", num: true }, { k: "itl_moyen", l: "ITL moyen", num: true, f: (v) => fmt(v, 2) },
                { k: "demande_par_point", l: "Demande / point", num: true, f: fmt }, { k: "score_ouverture", l: "Score d'ouverture", num: true, f: (v) => fmt(v, 0) }]} />}</State>
            </Card>
          </div>
        </>
      )}</State>
    </>
  );
}

/* ============================================================ MODE RURAL */
const IPS_LABELS = { calendrier: "Calendrier de campagne", flux_saisonniers: "Flux saisonniers", revenus_attendus: "Revenus agricoles", cooperatives: "Coopératives", accessibilite: "Accessibilité" };
const IPS_DEFAULT = { calendrier: 0.35, flux_saisonniers: 0.2, revenus_attendus: 0.25, cooperatives: 0.1, accessibilite: 0.1 };

function Rural() {
  const all = useApi("/api/liquidity/rural/tout");
  const att = useApi("/api/liquidity/rural/rattachement");
  const hier = useApi("/api/rural/hierarchie");
  const [dep, setDep] = useState(""), [spf, setSpf] = useState("");
  const [w, setW] = useState(IPS_DEFAULT), [wi, setWi] = useState(null), [loc, setLoc] = useState("Soubré");
  const tot = Object.values(w).reduce((a, b) => a + b, 0) || 1;
  const spOf = useMemo(() => Object.fromEntries((att.data || []).map((a) => [a.localite, a])), [att.data]);
  const deps = useMemo(() => [...new Set((att.data || []).map((a) => a.departement).filter(Boolean))].sort(), [att.data]);
  const sps = useMemo(() => [...new Set((att.data || []).filter((a) => a.sous_prefecture && (!dep || a.departement === dep)).map((a) => a.sous_prefecture))].sort(), [att.data, dep]);
  const vill = useApi(spf ? "/api/rural/localites?" + qs({ sous_prefecture: spf, limit: 3000 }) : null);
  const spInfo = (hier.data || []).find((h) => h.sous_prefecture === spf);
  const rr = useMemo(() => (all.data || []).filter((r) => (!dep || spOf[r.localite]?.departement === dep) && (!spf || spOf[r.localite]?.sous_prefecture === spf)).map((r) => {
    const ips = Object.keys(w).reduce((a, k) => a + (100 * w[k] / tot) * (r["n_" + k] ?? 0), 0);
    return { ...r, sp: spOf[r.localite]?.sous_prefecture || "—", ips, priorite: 0.85 * ips + 0.15 * 100 * (r.completude ?? 0) };
  }), [all.data, w, tot, dep, spf, spOf]);
  const weeks = useMemo(() => [...new Set((all.data || []).map((r) => r.semaine))].sort(), [all.data]);
  useEffect(() => { if (weeks.length && wi == null) setWi(Math.max(0, weeks.length - 10)); }, [weeks]);
  const wk = weeks[wi ?? 0];
  const cur = useMemo(() => rr.filter((r) => r.semaine === wk).sort((a, b) => b.priorite - a.priorite), [rr, wk]);
  const locs = useMemo(() => [...new Set(rr.map((r) => r.localite))].sort(), [rr]);
  const hist = useMemo(() => rr.filter((r) => r.localite === loc).map((d) => ({ ...d, bande: [d.prev_bas / 1e6, d.prev_haut / 1e6], obs: d.besoin_liquidite_fcfa / 1e6, prev: d.prev_besoin / 1e6 })), [rr, loc]);
  const row = cur.find((r) => r.localite === loc);
  const layers = useMemo(() => [
    ...(spf && vill.data ? [{ type: "circles", data: vill.data, color: () => "#9AA0AA", radius: () => 3,
      tip: (d) => `<b>${d.nom}</b> (${d.type_lieu})<br>Localité OSM de ${d.sous_prefecture} — pas de score IPS` }] : []),
    { type: "circles", data: cur, color: (d) => ramp(d.ips / 100), stroke: "#B34700", radius: (d) => 5 + 14 * Math.sqrt(d.prev_besoin / Math.max(1, ...cur.map((x) => x.prev_besoin))),
      tip: (d) => `<b>${d.localite}</b> (${d.filiere})<br>${spOf[d.localite]?.sous_prefecture ? "Sous-préfecture : " + spOf[d.localite].sous_prefecture + "<br>" : ""}IPS : ${Math.round(d.ips)}<br>Besoin prévu S+4 : ${fmt(d.prev_besoin)} FCFA` }],
    [cur, spf, vill.data, spOf]);
  const parts = row ? Object.keys(w).map((k) => [IPS_LABELS[k], (100 * w[k] / tot) * (row["n_" + k] ?? 0)]).sort((a, b) => b[1] - a[1]) : [];
  return (
    <State s={all}>{all.data && (
      <>
        <Card title="Pondérations du moteur de fusion (IPS)" sub="Modifiez les poids : le classement se recalcule instantanément (normalisés à 100 %)"
          right={<button className="tab" onClick={() => setW(IPS_DEFAULT)}>Réinitialiser</button>}>
          <div className="filters" style={{ marginBottom: 0 }}>{Object.keys(w).map((k) => <Slider key={k} label={IPS_LABELS[k]} value={w[k]} min={0} max={1} step={0.05} onChange={(v) => setW({ ...w, [k]: v })} fmtv={(v) => Math.round(100 * v / tot) + " %"} />)}</div>
        </Card>
        <div className="filters">
          <Select label="Département" value={dep} onChange={(v) => { setDep(v); setSpf(""); }} options={[{ v: "", l: "Tous" }, ...deps]} />
          <Select label="Sous-préfecture" value={spf} onChange={setSpf} options={[{ v: "", l: "Toutes" }, ...sps]} />
          <label className="field" style={{ minWidth: 320 }}><span>Semaine : <b style={{ color: "var(--ink)" }}>{wk ? dateFr(wk) : ""}</b></span>
            <input type="range" min={0} max={weeks.length - 1} value={wi ?? 0} onChange={(e) => setWi(Number(e.target.value))} style={{ padding: 0 }} /></label>
        </div>
        {spf && <p className="muted" style={{ marginBottom: 10 }}>{spf}{spInfo ? ` : ${fmt(spInfo.population_total)} habitants (RGPH 2021) · ${fmt(spInfo.n_villages)} village(s), ${fmt(spInfo.n_hameaux)} hameau(x) dans OSM (points gris)` : ""} · {cur.length} localité(s) avec un score IPS.</p>}
        {!cur.length && <div className="state">Aucune localité scorée dans cette sélection. Le module Liquidité ne suit que {fmt(new Set((all.data || []).map((r) => r.localite)).size)} localités rurales (simulées).</div>}
        <div className="grid g-map">
          <Card title="Carte du potentiel" sub="Couleur = IPS · taille = besoin de liquidité prévu"><Map layers={layers} height={460} center={[7.1, -6.3]} zoom={6} onPick={(d) => setLoc(d.localite)} /></Card>
          <Card title={"Classement des localités — semaine du " + (wk ? wk.split("-").reverse().join("/") : "")} right={<button className="tab" onClick={() => toCsv(cur, `OEMI_rural_${wk}.csv`)}><Icon nom="telecharger" size={15} /> Exporter (CSV)</button>}>
            <Table rows={cur} max={80} onRow={(r) => setLoc(r.localite)} active={(r) => r.localite === loc} cols={[{ k: "localite", l: "Localité" }, { k: "sp", l: "Sous-préf." }, { k: "filiere", l: "Filière" }, { k: "ips", l: "IPS", num: true, f: (v) => fmt(v, 0) },
              { k: "prev_besoin", l: "Besoin S+4", num: true, f: fmt }, { k: "prev_bas", l: "Bas (P10)", num: true, f: fmt }, { k: "prev_haut", l: "Haut (P90)", num: true, f: fmt },
              { k: "completude", l: "Complétude", num: true, f: (v) => (v == null ? "—" : pct(v)) }, { k: "priorite", l: "Priorité", num: true, f: (v) => fmt(v, 0) }]} />
          </Card>
        </div>
        <Card title={"Besoin de liquidité des points OM — " + loc} sub="Prévision à 4 semaines avec intervalle à 80 %" right={<Select label="Localité" value={loc} onChange={setLoc} options={locs} />}>
          <ResponsiveContainer width="100%" height={320}>
            <ComposedChart data={hist}><CartesianGrid strokeDasharray="3 3" stroke="#8884" /><XAxis dataKey="semaine" minTickGap={60} /><YAxis unit=" M" /><Tooltip formatter={(v) => (Array.isArray(v) ? v.map((x) => fmt(x, 1)).join(" – ") : fmt(v, 1)) + " M"} /><Legend />
              <Area dataKey="bande" name="Intervalle 80 %" stroke="none" fill={ORANGE} fillOpacity={0.18} />
              <Line dataKey="obs" name="Besoin observé (synthétique)" stroke="#16181D" dot={false} strokeWidth={2} /><Line dataKey="prev" name="Prévision S+4" stroke={ORANGE} dot={false} strokeWidth={2} />
            </ComposedChart>
          </ResponsiveContainer>
          {row && <p className="muted">Décomposition de l'IPS cette semaine : {parts.map(([k, v]) => `${k} ${fmt(v, 0)} pts`).join(" · ")} · complétude des données {row.completude == null ? "—" : pct(row.completude)}.</p>}
        </Card>
      </>
    )}</State>
  );
}

/* ============================================================ MODÈLES */
function Modeles() {
  const m = useApi("/api/liquidity/metrics");
  return (
    <State s={m}>{m.data && (() => {
      const u = Object.entries(m.data.urbain_par_horizon).map(([h, x]) => ({ horizon: "J+" + h, wape: x.modele.WAPE, naif7: x["naif_J-7"].WAPE, moy28: x.naif_moy28.WAPE, auc: x.AUC_ITL, aucn: x.AUC_naif,
        brier: x.Brier_ITL, briern: x.Brier_naif, cap: x.capture20_ITL, capn: x.capture20_naif }));
      const fi = Object.entries(m.data.importance_familles).map(([k, v]) => ({ famille: k, v: v * 100 })).sort((a, b) => a.v - b.v);
      const r = m.data.rural;
      return (
        <>
          <Card title="Mode urbain — prévision du cash-out journalier" sub="Période de test : juillet → octobre 2026 (validation chronologique stricte)">
            <Table rows={u} cols={[{ k: "horizon", l: "Horizon" }, { k: "wape", l: "WAPE modèle", num: true, f: (v) => fmt(v, 3) }, { k: "naif7", l: "WAPE naïf J-7", num: true, f: (v) => fmt(v, 3) }, { k: "moy28", l: "WAPE moy. 28 j", num: true, f: (v) => fmt(v, 3) },
              { k: "auc", l: "AUC ITL", num: true, f: (v) => fmt(v, 3) }, { k: "aucn", l: "AUC naïf", num: true, f: (v) => fmt(v, 3) }, { k: "brier", l: "Brier ITL", num: true, f: (v) => fmt(v, 3) }, { k: "briern", l: "Brier naïf", num: true, f: (v) => fmt(v, 3) },
              { k: "cap", l: "Capture @20 % ITL", num: true, f: (v) => fmt(v, 3) }, { k: "capn", l: "Capture @20 % naïf", num: true, f: (v) => fmt(v, 3) }]} />
            <p className="muted">WAPE = Σ|erreur| / Σ réel. AUC : capacité de l'ITL à distinguer les jours de rupture. Capture @20 % : part des ruptures évitables si l'on réapprovisionne chaque jour les 20 % de points au score le plus élevé.</p>
          </Card>
          <div className="grid g2">
            <Card title="Importance des familles de facteurs">
              <ResponsiveContainer width="100%" height={300}><BarChart data={fi} layout="vertical" margin={{ left: 40 }}><CartesianGrid strokeDasharray="3 3" stroke="#8884" /><XAxis type="number" unit=" %" /><YAxis type="category" dataKey="famille" width={170} />
                <Tooltip formatter={(v) => fmt(v, 1) + " %"} /><Bar dataKey="v" fill={ORANGE} /></BarChart></ResponsiveContainer>
            </Card>
            <Card title="Mode rural — besoin hebdomadaire à S+4" sub="Test : sept. 2025 → nov. 2026">
              <Table rows={[{ m: "OEMI (XGBoost + IPS)", ...r.modele }, { m: "Naïf même semaine N-1", ...r["naif_S-52"] }, { m: "Naïf dernière observation", ...r.naif_dernier_obs }]}
                cols={[{ k: "m", l: "Modèle" }, { k: "MAE", l: "MAE", num: true, f: fmt }, { k: "RMSE", l: "RMSE", num: true, f: fmt }, { k: "WAPE", l: "WAPE", num: true, f: (v) => fmt(v, 3) }]} />
              <p className="muted">Couverture de l'intervalle à 80 % sur le test : {pct(r.couverture_IC80)} · corrélation IPS / besoin par unité de production : {fmt(r.corr_IPS_besoin, 2)}.</p>
            </Card>
          </div>
        </>
      );
    })()}</State>
  );
}

/* ============================================================ DONNÉES */
function Donnees() {
  return (
    <div className="grid g2">
      <Card title="Sources (MVP)">
        <Table rows={[
          { s: "Orange Money (simulé)", c: "Cash-in, cash-out, fonds de caisse, ruptures par point", t: "Synthétique" },
          { s: "Mobilité (simulée)", c: "Présence agrégée par commune et par jour", t: "Synthétique" },
          { s: "Calendriers", c: "Jours fériés CI 2025-2026, jours de paie, jours de marché", t: "Public / hypothèses" },
          { s: "Conseil Café-Cacao / CCA", c: "Calendrier des campagnes cacao et anacarde", t: "Public (forme simplifiée)" },
          { s: "RGPH 2021 / OSM", c: "Contexte territorial (phase 2)", t: "Public / ODbL" },
        ]} cols={[{ k: "s", l: "Source" }, { k: "c", l: "Contenu" }, { k: "t", l: "Statut" }]} />
      </Card>
      <Card title="Règles et limites">
        <ul className="muted" style={{ lineHeight: 1.7 }}>
          <li>Les scores sont des <b>aides à la décision, jamais des garanties</b> : chaque fiche affiche les facteurs, la complétude et l'incertitude.</li>
          <li>Validation <b>chronologique</b> stricte : les modèles ne voient jamais la période de test.</li>
          <li>Les flux de population et revenus agricoles utilisés en prévision sont eux-mêmes des <b>prévisions</b> (bruit croissant avec l'horizon).</li>
          <li>Hors périmètre : données individuelles, trajectoires, prédiction garantie de chiffre d'affaires, déploiement industriel.</li>
          <li>Conformité : agrégation au niveau point / zone ; hébergement local et autorisation ARTCI requis avant tout passage sur données réelles (loi n° 2013-450).</li>
        </ul>
      </Card>
    </div>
  );
}
