import React, { useEffect, useMemo, useState } from "react";
import { ResponsiveContainer, LineChart, Line, ComposedChart, Scatter, XAxis, YAxis, Tooltip, CartesianGrid, Legend, BarChart, Bar, Cell, ReferenceLine } from "recharts";
import { useApi, qs, fmt, fcfa, pct, day } from "../api.js";
import { Card, Kpi, State, Select, Table, Synth, Slider, Chip, toCsv, Icon } from "../ui.jsx";
import Map from "../Map.jsx";
import MaxIt from "./MaxIt.jsx";
import Potentiel from "./Potentiel.jsx";
import Implantation from "./Implantation.jsx";
import { EcoLocale, Collectivite, Validation } from "./Domaine4.jsx";

const ORANGE = "#FF7900", BLUE = "#1a7fb5", GREEN = "#32c832", PURPLE = "#7A5CB8", GREY = "#9AA0AA";
const ramp = (x) => { const a = [255, 241, 229], b = [179, 71, 0]; x = Math.max(0, Math.min(1, x || 0));
  return `rgb(${a.map((c, i) => Math.round(c + (b[i] - c) * x)).join(",")})`; };

/** Une fonctionnalité de Flux Vision par entrée du menu latéral : `onglet` = freq | redr | prev | eco | coll | terr | scen | maxit | valid | gouv. */
export default function Flux({ onglet = "freq" }) {
  const dates = useApi("/api/flux/dates");
  return (
    <>
      {onglet === "freq" && <Freq dates={dates.data} />}
      {onglet === "terr" && <Terr dates={dates.data} />}
      {onglet === "ipet" && <Potentiel />}
      {onglet === "implantation" && <Implantation />}
      {onglet === "redr" && <Redr />}
      {onglet === "prev" && <Prev />}
      {onglet === "eco" && <EcoLocale dates={dates.data} iae={<Eco />} />}
      {onglet === "coll" && <Collectivite dates={dates.data} />}
      {onglet === "valid" && <Validation />}
      {onglet === "scen" && <Scen />}
      {onglet === "maxit" && <MaxIt />}
      {onglet === "gouv" && <Gouv />}
    </>
  );
}

const METRICS = {
  estim_recalibree: ["Fréquentation redressée", (d) => `Personnes : ${fmt(d.estim_recalibree)}`],
  estim_france: ["Méthode France (non adaptée)", (d) => `Méthode France : ${fmt(d.estim_france)}`],
  sim_orange_observees: ["SIM Orange brutes", (d) => `SIM Orange : ${fmt(d.sim_orange_observees)}`],
  indice_activite: ["Indice d'activité OM", (d) => `Indice d'activité : ${fmt(d.indice_activite)}`],
  part_navetteurs: ["Part de navetteurs", (d) => `Navetteurs : ${fmt(d.part_navetteurs)} %`],
};

function Freq({ dates }) {
  const [jour, setJour] = useState("2026-09-15"), [metric, setMetric] = useState("estim_recalibree"), [sel, setSel] = useState([]);
  useEffect(() => { if (dates && (jour < day(dates.min) || jour > day(dates.max))) setJour(day(dates.max)); }, [dates]);
  const j = useApi(jour ? "/api/flux/jour?" + qs({ jour }) : null);
  const hex = useMemo(() => (j.data?.hexagones || []).filter((d) => !sel.length || sel.includes(d.commune)), [j.data, sel]);
  const communes = useMemo(() => [...new Set((j.data?.profils || []).map((p) => p.commune))].sort(), [j.data]);
  const vmax = j.data?.vmax?.[metric] || 1;
  const layers = useMemo(() => [{ type: "hexes", data: hex, color: (d) => ramp(d[metric] / vmax),
    tip: (d) => `<b>${d.commune}</b><br>${METRICS[metric][1](d)}` }], [hex, metric, vmax]);
  const k = j.data?.kpi;
  return (
    <>
      <div className="filters">
        <label className="field"><span>Jour</span><input type="date" value={jour} min={day(dates?.min)} max={day(dates?.max)} onChange={(e) => setJour(e.target.value)} /></label>
        <Select label="Indicateur" value={metric} onChange={setMetric} options={Object.entries(METRICS).map(([v, [l]]) => ({ v, l }))} />
      </div>
      <div className="tabs">{communes.map((c) => <Chip key={c} on={sel.includes(c)} onClick={() => setSel(sel.includes(c) ? sel.filter((x) => x !== c) : [...sel, c])}>{c}</Chip>)}</div>
      <State s={j}>{k && (
        <>
          <div className="grid g4" style={{ marginBottom: 14 }}>
            <Kpi label="Personnes présentes (redressé)" value={fmt(k.redresse / 1e6, 2) + " M"} />
            <Kpi label="Méthode France" value={fmt(k.france / 1e6, 2) + " M"} tone="bad" hint={`${k.france / k.redresse_tous - 1 >= 0 ? "+" : ""}${fmt(100 * (k.france / k.redresse_tous - 1))} % de surestimation`} />
            <Kpi label="Hexagones affichés" value={fmt(k.hex_affiches)} hint={`${fmt(k.hex_masques)} masqués (< ${k.seuil} pers.)`} tone="blue" />
            <Kpi label="Alertes d'anomalie ce jour" value={fmt(k.alertes)} tone="ok" />
          </div>
          <div className="grid g-map">
            <Card title={METRICS[metric][0]} sub="Zones hexagonales de ~0,74 km² ; plus foncé = valeur plus élevée"
              right={<button className="tab" onClick={() => toCsv(hex, `fluxvision_${jour}.csv`)}><Icon nom="telecharger" size={15} /> Exporter (CSV)</button>}>
              <Map layers={layers} height={480} center={[5.35, -4.02]} zoom={11} />
            </Card>
            <Card title="Profils de présence par commune" sub="Résidents, navetteurs, visiteurs, transfrontaliers (roaming agrégé), en % des personnes présentes">
              <ResponsiveContainer width="100%" height={440}>
                <BarChart data={[...j.data.profils].sort((a, b) => a.Navetteurs - b.Navetteurs)} layout="vertical" margin={{ left: 30 }}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#8884" /><XAxis type="number" unit=" %" domain={[0, 100]} ticks={[0, 25, 50, 75, 100]} /><YAxis type="category" dataKey="commune" width={90} />
                  <Tooltip formatter={(v) => v + " %"} /><Legend />
                  <Bar dataKey="Résidents" stackId="a" fill={BLUE} /><Bar dataKey="Navetteurs" stackId="a" fill={ORANGE} />
                  <Bar dataKey="Visiteurs" stackId="a" fill={GREEN} /><Bar dataKey="Transfrontaliers" stackId="a" fill={PURPLE} />
                </BarChart>
              </ResponsiveContainer>
            </Card>
          </div>
        </>
      )}</State>
    </>
  );
}

function Redr() {
  const r = useApi("/api/flux/redressement");
  return (
    <State s={r}>{r.data && (() => {
      const M = r.data.metrics, red = Object.entries(M.redressement).map(([m, v]) => ({ m, MAPE: v.MAPE, biais: v.biais_total }));
      const e = M.enquetes;
      const bc = r.data.communes.map((c) => ({ commune: c.commune, "Méthode France": 100 * (c.estim_france / c.presence_reelle - 1),
        "Part régionale seule": 100 * (c.estim_part_regionale / c.presence_reelle - 1), "Redressement IA": 100 * (c.estim_recalibree / c.presence_reelle - 1) }))
        .sort((a, b) => a["Méthode France"] - b["Méthode France"]);
      return (
        <>
          <div className="grid g2">
            <Card title="Pourquoi la méthode française ne marche pas ici">
              <ul className="muted" style={{ lineHeight: 1.7 }}>
                <li><b>France :</b> 1 personne ≈ 1 SIM ; on divise les SIM Orange vues par la part de marché nationale.</li>
                <li><b>Côte d'Ivoire :</b> environ 2 SIM par habitant et une part Orange variable selon les communes : cette méthode <b>surestime fortement</b> la population.</li>
                <li><b>Redressement adapté :</b> un modèle apprend <i>population réelle / SIM vues</i> à partir de comptages d'enquêtes terrain, avec part de marché régionale, multi-SIM, bâti, éclairage nocturne, commerces et type de jour.</li>
              </ul>
              <div className="synth">Calage sur {e.hexagones} hexagones enquêtés ({pct(e.part_hexagones)} de la grille), {e.jours} jours de comptage ; évaluation sur les {fmt(100 - 100 * e.part_hexagones)} % d'hexagones jamais enquêtés.</div>
            </Card>
            <Card title="Erreur d'estimation de la population présente" sub="MAPE moyen par hexagone">
              <ResponsiveContainer width="100%" height={300}>
                <BarChart data={red}><CartesianGrid strokeDasharray="3 3" stroke="#8884" /><XAxis dataKey="m" tickFormatter={(v) => v.split(" (")[0]} interval={0} /><YAxis tickFormatter={(v) => pct(v)} />
                  <Tooltip formatter={(v) => pct(v, 1)} /><Bar dataKey="MAPE">{red.map((x, i) => <Cell key={i} fill={i === red.length - 1 ? ORANGE : GREY} />)}</Bar></BarChart>
              </ResponsiveContainer>
            </Card>
          </div>
          <Card title="Écart à la population réelle, par commune" sub="Chaque méthode comparée à la présence réelle simulée (en %)">
            <ResponsiveContainer width="100%" height={380}>
              <BarChart data={bc} layout="vertical" margin={{ left: 30 }}><CartesianGrid strokeDasharray="3 3" stroke="#8884" /><XAxis type="number" unit=" %" /><YAxis type="category" dataKey="commune" width={90} />
                <Tooltip formatter={(v) => fmt(v, 1) + " %"} /><Legend />
                <Bar dataKey="Méthode France" fill="#B0B0B0" /><Bar dataKey="Part régionale seule" fill="#7F7F7F" /><Bar dataKey="Redressement IA" fill={ORANGE} /></BarChart>
            </ResponsiveContainer>
          </Card>
        </>
      );
    })()}</State>
  );
}

function Prev() {
  const [c, setC] = useState("Adjamé"), [z, setZ] = useState(3.5);
  const com = useApi("/api/flux/communes?jour=2026-09-15");
  const prev = useApi("/api/flux/previsions?" + qs({ commune: c }));
  const ano = useApi("/api/flux/anomalies");
  const met = useApi("/api/flux/metrics");
  const al = (ano.data || []).filter((a) => Math.abs(a.z) >= z);
  const pts = al.filter((a) => a.commune === c).map((a) => ({ date: a.date, alerte: a.presence }));
  const w = met.data?.prevision_WAPE, an = met.data?.anomalies;
  return (
    <>
      <div className="filters">
        <Select label="Commune" value={c} onChange={setC} options={(com.data || []).map((x) => x.commune).sort()} />
        <Slider label="Seuil d'alerte (score z)" value={z} min={2} max={6} step={0.5} onChange={setZ} />
      </div>
      <Card title={"Fréquentation et prévision à 14 jours — " + c} sub="Depuis juin 2026 ; la période de test commence le 1er août">
        <State s={prev}>{prev.data && (
          <ResponsiveContainer width="100%" height={340}>
            <ComposedChart data={prev.data.map((d) => ({ ...d, alerte: pts.find((p) => p.date === d.date)?.alerte }))}><CartesianGrid strokeDasharray="3 3" stroke="#8884" />
              <XAxis dataKey="date" minTickGap={40} /><YAxis tickFormatter={(v) => fmt(v / 1e3) + " k"} /><Tooltip formatter={fmt} /><Legend />
              <Line dataKey="observe" name="Fréquentation estimée" stroke="#6B7280" dot={false} strokeWidth={2} />
              <Line dataKey="prevu" name="Prévision J+14" stroke={ORANGE} dot={false} strokeWidth={2} />
              <Line dataKey="naif" name="Naïf J-14" stroke={GREY} dot={false} strokeDasharray="5 4" />
              <Scatter dataKey="alerte" name="Alerte" fill="#cd3c14" />
              <ReferenceLine x="2026-08-01" stroke={GREY} strokeDasharray="3 3" />
            </ComposedChart>
          </ResponsiveContainer>
        )}</State>
      </Card>
      <State s={met}>{w && an && (
        <div className="grid g3" style={{ marginBottom: 14 }}>
          <Kpi label="WAPE commune (modèle)" value={pct(w.commune.modele, 1)} hint={"naïf : " + pct(w.commune["naif_J-14"], 1)} />
          <Kpi label="WAPE hexagone (modèle)" value={pct(w.hexagone.modele, 1)} hint={"naïf : " + pct(w.hexagone["naif_J-14"], 1)} />
          <Kpi label="Anomalies simulées détectées" value={`${an.detectees} / ${an.anomalies_injectees}`} tone="ok" hint={`${an.fausses_alertes} fausses alertes / ${fmt(an.commune_jours_testes)} commune-jours`} />
        </div>
      )}</State>
      <Card title="Journal des alertes" sub="Toutes communes, période de test">
        <State s={ano}><Table rows={al} cols={[{ k: "date", l: "Date" }, { k: "commune", l: "Commune" }, { k: "z", l: "Score z", num: true, f: (v) => fmt(v, 1) },
          { k: "ecart_pct", l: "Écart vs prévision", num: true, f: (v) => (v > 0 ? "+" : "") + fmt(v, 0) + " %" }, { k: "anomalie", l: "Événement simulé", f: (v) => v || "— (non simulé : à qualifier)" }]} /></State>
      </Card>
    </>
  );
}

function Eco() {
  const iae = useApi("/api/flux/iae");
  const [sel, setSel] = useState(["Abobo", "Adjamé", "Plateau"]);
  const all = useMemo(() => [...new Set((iae.data || []).map((x) => x.commune))].sort(), [iae.data]);
  const serie = useMemo(() => { const by = {}; (iae.data || []).forEach((r) => { (by[r.mois] ||= { mois: r.mois })[r.commune] = r.iae; }); return Object.values(by); }, [iae.data]);
  const last = useMemo(() => { const d = iae.data || []; const m = d.length ? d[d.length - 1].mois : null; return d.filter((x) => x.mois === m).sort((a, b) => b.iae - a.iae); }, [iae.data]);
  const colors = [ORANGE, GREEN, BLUE, PURPLE, "#cd3c14", "#7F7F7F", "#ffb400", "#16A085", "#8E44AD", "#2C3E50"];
  return (
    <State s={iae}>
      <Card title="Indice d'Activité Économique (IAE) par commune" sub="Couche Orange Money agrégée, base 100 = moyenne nov. 2025 → janv. 2026">
        <div className="tabs">{all.map((c) => <Chip key={c} on={sel.includes(c)} onClick={() => setSel(sel.includes(c) ? sel.filter((x) => x !== c) : [...sel, c])}>{c}</Chip>)}</div>
        <ResponsiveContainer width="100%" height={340}>
          <LineChart data={serie}><CartesianGrid strokeDasharray="3 3" stroke="#8884" /><XAxis dataKey="mois" /><YAxis domain={["auto", "auto"]} /><Tooltip formatter={(v) => fmt(v, 0)} /><Legend />
            <ReferenceLine y={100} stroke={GREY} strokeDasharray="3 3" />
            {sel.map((c) => <Line key={c} dataKey={c} stroke={colors[all.indexOf(c) % colors.length]} strokeWidth={2} />)}
          </LineChart>
        </ResponsiveContainer>
      </Card>
      <Card title={"Classement — " + day(last[0]?.mois)} sub="Moyennes journalières. IAE = 45 % volume OM + 35 % paiements marchands + 20 % fréquentation. Usage : mairies, coopératives, PME."
        right={<button className="tab" onClick={() => toCsv(iae.data, "IAE_communes.csv")}><Icon nom="telecharger" size={15} /> Exporter l'IAE (CSV)</button>}>
        <Table rows={last} cols={[{ k: "commune", l: "Commune" }, { k: "iae", l: "IAE", num: true, f: (v) => fmt(v, 0) }, { k: "presence", l: "Fréquentation/j", num: true, f: fmt },
          { k: "paiements", l: "Paiements marchands/j", num: true, f: fmt }, { k: "paiements_pour_1000", l: "Paiements / 1 000 pers.", num: true, f: (v) => fmt(v, 1) }, { k: "volume", l: "Volume OM/j", num: true, f: fcfa }]} />
      </Card>
    </State>
  );
}

function Scen() {
  const [up, setUp] = useState(0.15), [rad, setRad] = useState(0.8);
  const [q, setQ] = useState({ up: 0.15, rad: 0.8 });
  useEffect(() => { const t = setTimeout(() => setQ({ up, rad }), 350); return () => clearTimeout(t); }, [up, rad]);
  const s = useApi("/api/flux/scenario?" + qs({ uplift: q.up, rayon: q.rad }));
  const layers = useMemo(() => s.data ? [
    { type: "hexes", data: s.data.hexagones, color: (d) => ramp(d.gain_presence / s.data.vmax), tip: (d) => `<b>${d.commune}</b><br>+${fmt(d.gain_presence)} pers./jour` },
    { type: "circles", data: s.data.stations.map((x) => ({ ...x, lat: x.lat, lon: x.lon })), color: () => "#1a1a1a", radius: () => 6, tip: (d) => `<b>Station ${d.station}</b>` },
  ] : [], [s.data]);
  return (
    <>
      <Card title="Simulation : ouverture d'une ligne de métro nord-sud" sub="Tracé indicatif ; hypothèses paramétrables, à recaler sur les études du projet.">
        <div className="filters">
          <Slider label="Hausse au pied des stations" value={up} min={0.05} max={0.5} step={0.05} onChange={setUp} fmtv={(v) => "+" + Math.round(v * 100) + " %"} />
          <Slider label="Rayon d'influence" value={rad} min={0.4} max={2} step={0.1} onChange={setRad} fmtv={(v) => v.toFixed(1) + " km"} />
        </div>
        <State s={s}>{s.data && (
          <>
            <div className="grid g3" style={{ marginBottom: 14 }}>
              <Kpi label="Personnes supplémentaires / jour" value={fmt(s.data.kpi.gain_presence)} />
              <Kpi label="Volume OM additionnel / jour" value={fcfa(s.data.kpi.gain_volume)} tone="ok" />
              <Kpi label="Hexagones impactés (> +2 %)" value={fmt(s.data.kpi.hex_impactes)} tone="blue" />
            </div>
            <div className="grid g-map">
              <Map layers={layers} height={470} center={[5.35, -4.02]} zoom={11} />
              <Table rows={s.data.stations} cols={[{ k: "station", l: "Station" }, { k: "gain_presence", l: "+ personnes/j", num: true, f: fmt }, { k: "gain_volume", l: "+ volume OM/j", num: true, f: fcfa }]} />
            </div>
          </>
        )}</State>
      </Card>
    </>
  );
}

function Gouv() {
  return (
    <div className="grid g2">
      <Card title="Sources du MVP">
        <Table rows={[
          { s: "Flux mobilité", d: "SIM Orange distinctes par hexagone et par jour", t: "Synthétique" },
          { s: "Orange Money", d: "Retraits, paiements marchands, volumes agrégés", t: "Synthétique" },
          { s: "Enquêtes terrain", d: "Comptages sur ~8 % des hexagones, 6 jours", t: "Synthétique" },
          { s: "Imagerie satellite", d: "Densité du bâti, éclairage nocturne", t: "Synthétique (phase 2 : sources ouvertes)" },
          { s: "OpenStreetMap", d: "Commerces, marchés, gares", t: "Synthétique (phase 2 : OSM, ODbL)" },
          { s: "RGPH 2021 / INS", d: "Population de référence par commune", t: "Ordres de grandeur simulés, à remplacer par le RGPH" },
        ]} cols={[{ k: "s", l: "Source" }, { k: "d", l: "Données" }, { k: "t", l: "Statut" }]} />
      </Card>
      <Card title="Gouvernance et limites">
        <ul className="muted" style={{ lineHeight: 1.7 }}>
          <li><b>Côte d'Ivoire :</b> loi n° 2013-450, autorisation de l'ARTCI requise ; les données ne quittent pas le pays.</li>
          <li><b>Principe :</b> modèles centralisés, données hébergées localement dans chaque filiale.</li>
          <li><b>Confidentialité :</b> grille hexagonale (~0,74 km²), seuil de 50 personnes appliqué côté serveur, aucune donnée individuelle ni trajectoire.</li>
          <li><b>Limites :</b> les performances valident la méthode sur un monde simulé, pas la précision terrain. Le tracé du métro et ses effets sont indicatifs.</li>
        </ul>
      </Card>
    </div>
  );
}


const TCOL = { city: "#cd3c14", town: "#ff7900", village: "#32c832", hamlet: "#9AA0AA", commune: "#1F4E9C" };
const TLAB = { city: "ville", town: "ville moyenne", village: "village", hamlet: "hameau", commune: "commune d'Abidjan" };

function Terr({ dates }) {
  const [jour, setJour] = useState("2026-09-15"), [spf, setSpf] = useState(""), [type, setType] = useState(""), [q, setQ] = useState(""), [rayon, setRayon] = useState(1.5), [zone, setZone] = useState("pays");
  useEffect(() => { if (dates && (jour < day(dates.min) || jour > day(dates.max))) setJour(day(dates.max)); }, [dates]);
  const t = useApi(jour ? "/api/flux/localites?" + qs({ jour, sous_prefecture: spf, type_lieu: type, q, rayon, zone }) : null);
  const j = useApi(jour ? "/api/flux/jour?" + qs({ jour }) : null);
  const loc = t.data?.localites || [];
  const layers = useMemo(() => [
    { type: "hexes", data: j.data?.hexagones || [], color: (d) => ramp(d.estim_recalibree / (j.data?.vmax?.estim_recalibree || 1)),
      tip: (d) => `<b>${d.commune}</b><br>Personnes : ${fmt(d.estim_recalibree)}` },
    { type: "circles", data: loc, color: (d) => TCOL[d.type_lieu], radius: (d) => (d.type_lieu === "commune" ? 10 : d.couvert ? 7 : 4),
      tip: (d) => d.type_lieu === "commune" ? `<b>${d.nom}</b> (commune d'Abidjan)<br>` + (d.masque ? "Valeur masquée (< 50 personnes)" : `Fréquentation : ${fmt(d.presence)} personnes`)
        : `<b>${d.nom}</b> (${TLAB[d.type_lieu]})<br>${d.sous_prefecture}<br>` + (d.couvert
        ? `Hexagone le plus proche : ${d.commune} (${d.dist_km} km)<br>` + (d.masque ? "Valeur masquée (< 50 personnes)" : `Fréquentation : ${fmt(d.presence)} personnes`)
        : `Hors couverture Atlas (${d.dist_km} km)`) },
  ], [j.data, loc]);
  const sps = t.data?.sous_prefectures || [];
  const resume = t.data?.resume || [];
  const cur = resume.find((r) => r.sous_prefecture === spf);
  return (
    <>
      <div className="filters">
        <label className="field"><span>Jour</span><input type="date" value={jour} min={dates ? day(dates.min) : undefined} max={dates ? day(dates.max) : undefined} onChange={(e) => setJour(e.target.value)} /></label>
        <Select label="Étendue" value={zone} onChange={setZone} options={[{ v: "pays", l: "Côte d'Ivoire entière" }, { v: "abidjan", l: "Abidjan et périphérie" }]} />
        <Select label="Sous-préfecture" value={spf} onChange={setSpf} options={[{ v: "", l: "Toutes" }, ...sps]} />
        <Select label="Type" value={type} onChange={setType} options={[{ v: "", l: "Tous" }, ...Object.entries(TLAB).map(([v, l]) => ({ v, l }))]} />
        <label className="field"><span>Recherche par nom</span><input value={q} onChange={(e) => setQ(e.target.value)} placeholder="ex. Bingerville" /></label>
        <Slider label="Rayon de rattachement" value={rayon} min={0.3} max={5} step={0.1} onChange={setRayon} fmtv={(v) => v.toFixed(1) + " km"} />
      </div>
      <State s={t}>{t.data && (!sps.length ? (
        <Card title="Communes d'Abidjan, villes et villages">
          <div className="state">Aucune commune ni localité dans la zone couverte par Atlas. Si la table n'est pas chargée : <code>python src/load_localites.py</code></div>
        </Card>
      ) : (
        <>
          {cur && <div className="grid g4" style={{ marginBottom: 12 }}>
            <Kpi label="Localités" value={fmt(cur.n_localites)} hint={`${fmt(cur.n_couvertes)} couvertes par Atlas`} />
            <Kpi label="Fréquentation redressée" value={fmt(cur.presence)} hint={`${fmt(cur.n_hexagones)} hexagone(s) touché(s)`} />
            <Kpi label="Résidents présents" value={fmt(cur.residents)} />
            <Kpi label="Navetteurs · visiteurs" value={`${fmt(cur.navetteurs)} · ${fmt(cur.visiteurs)}`} />
          </div>}
          <Card title="Carte : fréquentation Atlas et localités OSM" sub="Les hexagones donnent la présence estimée ; chaque localité est rattachée à l'hexagone le plus proche dans le rayon choisi. Les localités plus éloignées sont hors couverture (points plus petits).">
            <div className="grid g-map">
              <div><Map layers={layers} height={480} />
                <div className="legend">{Object.entries(TLAB).map(([k, l]) => <span key={k}><i style={{ background: TCOL[k] }} />{l}</span>)}</div></div>
              <Table rows={loc} max={300} cols={[{ k: "nom", l: "Localité" }, { k: "type_lieu", l: "Type", f: (v) => TLAB[v] }, { k: "sous_prefecture", l: "Sous-préfecture" },
                { k: "commune", l: "Commune (hexagone)", f: (v) => v || "hors couverture" }, { k: "presence", l: "Personnes", num: true, f: (v) => (v == null ? "—" : fmt(v)) }]} />
            </div>
          </Card>
          <Card title="Synthèse par sous-préfecture" sub="Somme de la fréquentation des hexagones touchés par au moins une localité de la sous-préfecture (hexagones masqués exclus)"
            right={<button className="tab" onClick={() => toCsv(resume, `fluxvision_sous_prefectures_${jour}.csv`)}><Icon nom="telecharger" size={15} /> Exporter (CSV)</button>}>
            <Table rows={resume} cols={[{ k: "sous_prefecture", l: "Sous-préfecture" }, { k: "n_localites", l: "Localités", num: true, f: fmt }, { k: "n_couvertes", l: "Couvertes", num: true, f: fmt },
              { k: "n_hexagones", l: "Hexagones", num: true, f: fmt }, { k: "presence", l: "Fréquentation", num: true, f: fmt }, { k: "residents", l: "Résidents", num: true, f: fmt },
              { k: "navetteurs", l: "Navetteurs", num: true, f: fmt }, { k: "visiteurs", l: "Visiteurs", num: true, f: fmt }]} />
          </Card>
          <p className="muted">Zone d'étude FluxVision : Abidjan. Localités OSM observées ; fréquentation issue de données simulées (indicative). Un hexagone peut toucher plusieurs localités : les sommes d'une sous-préfecture comptent chaque hexagone une seule fois.</p>
        </>
      ))}</State>
    </>
  );
}
