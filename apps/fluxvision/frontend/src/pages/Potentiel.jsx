import React, { useMemo, useState } from "react";
import { ResponsiveContainer, ComposedChart, Line, Area, XAxis, YAxis, Tooltip, CartesianGrid, BarChart, Bar } from "recharts";
import { useApi, qs, fmt } from "../api.js";
import { Card, Kpi, State, Select, Table, Synth, Chip, toCsv } from "../ui.jsx";
import Map from "../Map.jsx";

const ORANGE = "#FF7900", BLUE = "#1a7fb5";
const DIM = { score_demographie: "Démographie", score_accessibilite: "Accessibilité", score_tissu_economique: "Tissu économique", score_activite: "Activité", score_dynamique_saisonnalite: "Dynamique" };
const ramp = (x) => { const a = [255, 241, 229], b = [179, 71, 0]; x = Math.max(0, Math.min(1, x || 0));
  return `rgb(${a.map((c, i) => Math.round(c + (b[i] - c) * x)).join(",")})`; };

/** IPET : classement des sous-préfectures ; mesures brutes tant que le modèle n'a pas écrit dans resultats.flux_ipet. */
function Ipet() {
  const [dep, setDep] = useState("");
  const deps = useApi("/api/ipet/departements");
  const d = useApi("/api/ipet?" + qs({ departement: dep }));
  const u = d.data?.unites || [];
  const calc = d.data?.calcule;
  const cols = calc
    ? [{ k: "rang", l: "Rang" }, { k: "sous_prefecture", l: "Sous-préfecture" }, { k: "departement", l: "Département" }, { k: "ipet", l: "IPET", f: (v) => fmt(v, 1) },
       ...Object.entries(DIM).map(([k, l]) => ({ k, l, f: (v) => fmt(v, 2) })), { k: "couverture", l: "Couverture" }]
    : [{ k: "sous_prefecture", l: "Sous-préfecture" }, { k: "departement", l: "Département" }, { k: "population_total", l: "Population RGPH", f: fmt },
       { k: "n_transport", l: "Points transport", f: fmt }, { k: "n_lieux_osm", l: "Lieux OSM", f: fmt }, { k: "n_localites", l: "Localités", f: fmt }];
  const top = useMemo(() => (calc ? u.slice(0, 15).map((r) => ({ nom: r.sous_prefecture, ipet: Number(r.ipet) })) : []), [u, calc]);
  return (
    <>
      <div className="filters">
        <Select label="Département" value={dep} onChange={setDep} options={[{ v: "", l: "Tous" }, ...(deps.data || []).map((x) => ({ v: x.departement, l: `${x.departement} (${x.n})` }))]} />
        <Chip on={false} onClick={() => toCsv(u, "ipet.csv")}>Exporter CSV</Chip>
      </div>
      <State s={d}>{d.data && (
        <>
          <Synth>Indice mixte : l'activité provient d'une simulation ; population RGPH 2021 et points OpenStreetMap sont réels.</Synth>
          {!calc && <div className="state" style={{ marginBottom: 12 }}>{d.data.note}</div>}
          <div className="grid g4" style={{ marginBottom: 12 }}>
            <Kpi label="Sous-préfectures" value={fmt(u.length)} />
            <Kpi label="Statut" value={calc ? "Calculé" : "Mesures brutes"} hint={calc ? `Période ${d.data.periode}` : "IPET en attente du modèle"} />
            {calc && d.data.poids.length > 0 && <Kpi label="Poids" value={d.data.poids.map((p) => `${(Number(p.poids) * 100).toFixed(0)}%`).join(" · ")} hint="par dimension" />}
          </div>
          {calc && <Card title="15 premières sous-préfectures"><ResponsiveContainer width="100%" height={280}>
            <BarChart data={top} layout="vertical" margin={{ left: 90 }}><CartesianGrid strokeDasharray="3 3" /><XAxis type="number" domain={[0, 100]} /><YAxis type="category" dataKey="nom" width={110} /><Tooltip /><Bar dataKey="ipet" fill={ORANGE} /></BarChart>
          </ResponsiveContainer></Card>}
          <Card title={calc ? "Classement IPET" : "Mesures brutes par sous-préfecture"}><Table cols={cols} rows={u} max={300} /></Card>
        </>
      )}</State>
    </>
  );
}

/** Fréquentation par carreau de 2 km : carte, indicateurs, série observée et prévision à 7 jours. */
function Zones() {
  const [zone, setZone] = useState("");
  const z = useApi("/api/zones/indicateurs");
  const zs = z.data?.zones || [];
  const cur = zone || zs[0]?.zone_code || "";
  const s = useApi(cur ? "/api/zones/serie?" + qs({ zone_code: cur, jours: 120 }) : null);
  const met = useApi("/api/zones/metriques");
  const vmax = Math.max(1, ...zs.map((r) => Number(r.frequentation_moy_jour) || 0));
  const layers = useMemo(() => [{ type: "circles", data: zs, color: (d) => ramp(d.frequentation_moy_jour / vmax), radius: () => 11,
    tip: (d) => `<b>${d.zone_code}</b><br>${d.commune} · ${d.type_zone || ""}<br>Fréquentation moy. : ${fmt(d.frequentation_moy_jour)}<br>Croissance annuelle : ${fmt(d.croissance_yoy_pct, 1)} %` }], [zs, vmax]);
  const serie = useMemo(() => {
    const o = (s.data?.observe || []).map((r) => ({ date: r.date, observe: Number(r.frequentation) }));
    const p = (s.data?.prevu || []).map((r) => ({ date: r.date, prevu: Number(r.valeur_prevue), bande: [Number(r.borne_basse), Number(r.borne_haute)] }));
    return [...o, ...p];
  }, [s.data]);
  const c = zs.find((r) => r.zone_code === cur);
  return (
    <State s={z}>{z.data && (
      <>
        <Synth />
        <div className="filters">
          <Select label="Carreau de 2 km" value={cur} onChange={setZone} options={zs.map((r) => ({ v: r.zone_code, l: `${r.zone_code} · ${r.commune}` }))} />
        </div>
        {c && <div className="grid g4" style={{ marginBottom: 12 }}>
          <Kpi label="Fréquentation moyenne" value={fmt(c.frequentation_moy_jour)} hint="90 derniers jours" />
          <Kpi label="Croissance annuelle" value={c.croissance_yoy_pct == null ? "—" : fmt(c.croissance_yoy_pct, 1) + " %"} />
          <Kpi label="Score fréquentation" value={fmt(c.score_frequentation_0_100, 0) + " / 100"} hint={`dynamique ${fmt(c.score_dynamique_0_100, 0)} / 100`} />
          <Kpi label="Contexte OSM" value={fmt(c.nb_lieux_osm)} hint={`${fmt(c.nb_supermarches)} supermarchés · ${fmt(c.nb_arrets_transport)} arrêts`} />
        </div>}
        <Card title="Carte des carreaux" sub="Couleur : fréquentation moyenne des 90 derniers jours. Les carreaux sont indépendants des hexagones H3.">
          <Map layers={layers} height={380} onPick={(d) => setZone(d.zone_code)} />
        </Card>
        <Card title={`Série observée et prévision à 7 jours — ${cur}`} sub="Bande : intervalle de prévision à 80 %."
          right={met.data?.wape_test != null ? <span className="muted">WAPE test : {fmt(met.data.wape_test * (met.data.wape_test < 1 ? 100 : 1), 2)} %</span> : null}>
          <State s={s}>{s.data && <ResponsiveContainer width="100%" height={300}>
            <ComposedChart data={serie}><CartesianGrid strokeDasharray="3 3" /><XAxis dataKey="date" minTickGap={40} /><YAxis /><Tooltip />
              <Area dataKey="bande" stroke="none" fill={ORANGE} fillOpacity={0.2} /><Line dataKey="observe" stroke={BLUE} dot={false} name="Observé" /><Line dataKey="prevu" stroke={ORANGE} dot={false} strokeWidth={2} name="Prévu" /></ComposedChart>
          </ResponsiveContainer>}</State>
        </Card>
        <Card title="Indicateurs par carreau"><Table cols={[{ k: "zone_code", l: "Carreau" }, { k: "commune", l: "Commune" }, { k: "type_zone", l: "Type" },
          { k: "frequentation_moy_jour", l: "Moy. 90 j", f: fmt }, { k: "croissance_yoy_pct", l: "Croiss. %", f: (v) => fmt(v, 1) }, { k: "score_frequentation_0_100", l: "Score" }]}
          rows={zs} onRow={(r) => setZone(r.zone_code)} active={(r) => r.zone_code === cur} max={150} /></Card>
      </>
    )}</State>
  );
}

export default function Potentiel({ onglet }) {
  return onglet === "ipet" ? <Ipet /> : <Zones />;
}
