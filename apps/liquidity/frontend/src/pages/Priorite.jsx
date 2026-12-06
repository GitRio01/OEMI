import React, { useEffect, useMemo, useState } from "react";
import { ResponsiveContainer, ComposedChart, LineChart, Line, Area, Bar, BarChart, Cell, XAxis, YAxis, Tooltip, CartesianGrid, Legend } from "recharts";
import { useApi, qs, fmt, fcfa, pct, day } from "../api.js";
import { Card, Kpi, State, Select, Table, Synth, Chip, toCsv, Icon } from "../ui.jsx";
import Map from "../Map.jsx";

const ORANGE = "#FF7900", BLUE = "#2E86C1", GREY = "#9AA0AA", RED = "#C0392B", GREEN = "#3A9D5D";
const NIVEAU = { "élevée": RED, "modérée": "#E67E22", "faible": GREEN };
const ZONES = { abidjan: "Abidjan", korhogo: "Korhogo", san_pedro: "San-Pédro", soubre: "Soubré" };
const zl = (z) => ZONES[z] || z;
const TABS = [["prio", "Priorité des points"], ["reco", "Rééquilibrage"], ["ips", "IPS rural par zone"], ["mod", "Modèle & limites"]];
const liste = (s) => (s ? String(s).split(" | ").filter(Boolean) : []);

export default function Priorite() {
  const dates = useApi("/api/liquidity/priorite/dates");
  const [tab, setTab] = useState("prio"), [jour, setJour] = useState(""), [h, setH] = useState("1"), [zone, setZone] = useState("");
  useEffect(() => { if (dates.data?.max && !jour) setJour(day(dates.data.max)); }, [dates.data]);
  return (
    <>
      <div className="page-h"><h1>Priorité et rééquilibrage</h1>
        <p className="muted">Quels points d'Orange Money risquent une rupture de cash, dans quel ordre agir, et quel point voisin peut les approvisionner.</p></div>
      <Synth>Données synthétiques : transactions simulées et positions fictives des points. Les scores aident à décider et à planifier, ils ne garantissent aucun résultat.</Synth>
      <div className="tabs">{TABS.map(([k, l]) => <Chip key={k} on={tab === k} onClick={() => setTab(k)}>{l}</Chip>)}</div>
      <State s={dates}>{dates.data && (
        <>
          {(tab === "prio" || tab === "reco") && (
            <div className="filters">
              <label className="field"><span>Date cible</span><input type="date" value={jour} min={day(dates.data.min)} max={day(dates.data.max)} onChange={(e) => setJour(e.target.value)} /></label>
              <Select label="Horizon" value={h} onChange={setH} options={(dates.data.horizons || [1]).map((x) => ({ v: String(x), l: "J+" + x }))} />
              {tab === "prio" && <Select label="Zone" value={zone} onChange={setZone} options={[{ v: "", l: "Toutes" }, ...(dates.data.zones || []).map((z) => ({ v: z, l: zl(z) }))]} />}
            </div>
          )}
          {tab === "prio" && jour && <Classement jour={jour} h={h} zone={zone} />}
          {tab === "reco" && jour && <Reco jour={jour} h={h} />}
          {tab === "ips" && <Ips />}
          {tab === "mod" && <Modele />}
        </>
      )}</State>
    </>
  );
}

function Classement({ jour, h, zone }) {
  const c = useApi("/api/liquidity/priorite/classement?" + qs({ jour, horizon: h, zone }));
  const [pid, setPid] = useState(null);
  const pts = c.data || [];
  const cur = pts.find((p) => p.point_id === pid) || pts[0];
  const layers = useMemo(() => [{ type: "circles", data: pts, color: (d) => NIVEAU[d.priority_level] || GREY, stroke: "#fff",
    radius: (d) => 4 + 8 * (d.p_rupture || 0),
    tip: (d) => `<b>${d.point_id}</b> · ${zl(d.zone)}<br>${d.point_type}<br>Priorité : ${fmt(d.priority_score, 1)} (rang ${d.priority_rank})<br>Risque de rupture : ${pct(d.p_rupture)}` }], [pts]);
  const alertes = pts.filter((p) => p.alert_itl === 1 || p.alert_itl === true);
  return (
    <State s={c}>{cur && (
      <>
        <div className="grid g4" style={{ marginBottom: 14 }}>
          <Kpi label="Points suivis" value={fmt(pts.length)} />
          <Kpi label="Alertes ITL" value={fmt(alertes.length)} tone="bad" hint="risque de rupture ≥ 10 %" />
          <Kpi label="Priorité élevée" value={fmt(pts.filter((p) => p.priority_level === "élevée").length)} tone="bad" hint="score ≥ 50" />
          <Kpi label="Risque moyen" value={pct(pts.reduce((a, p) => a + (p.p_rupture || 0), 0) / pts.length, 1)} tone="blue" />
        </div>
        <div className="grid g-map">
          <Card title="Carte des priorités" sub="Couleur = niveau de priorité · taille = risque de rupture · positions fictives">
            <Map layers={layers} height={460} center={[6.5, -5]} zoom={7} onPick={(d) => setPid(d.point_id)} /></Card>
          <Card title="Classement" sub="Rang de priorité (ITL 60 % · IPS 20 % · exposition 20 %)"
            right={<button className="tab" onClick={() => toCsv(pts, `OEMI_priorite_${jour}_J${h}.csv`)}><Icon nom="telecharger" size={15} /> Exporter (CSV)</button>}>
            <Table rows={pts} max={100} onRow={(r) => setPid(r.point_id)} active={(r) => r.point_id === cur.point_id} cols={[
              { k: "priority_rank", l: "#", num: true }, { k: "point_id", l: "Point" }, { k: "zone", l: "Zone", f: zl },
              { k: "p_rupture", l: "Risque", num: true, f: (v) => pct(v) }, { k: "priority_score", l: "Priorité", num: true, f: (v) => fmt(v, 1) },
              { k: "priority_level", l: "Niveau", f: (v) => <span className="pill" style={{ background: (NIVEAU[v] || GREY) + "22", color: NIVEAU[v] || GREY }}>{v}</span> }]} />
          </Card>
        </div>
        <Fiche p={cur} jour={jour} h={h} />
      </>
    )}</State>
  );
}

function Fiche({ p, jour, h }) {
  const f = useApi("/api/liquidity/priorite/facteurs?" + qs({ point_id: p.point_id, jour, horizon: h }));
  const s = useApi("/api/liquidity/priorite/point/" + encodeURIComponent(p.point_id) + "?" + qs({ horizon: h }));
  const fac = (f.data || []).map((x) => ({ ...x, effet: x.effet_points_proba, nom: `${x.libelle}${x.valeur ? " (" + x.valeur + ")" : ""}` })).sort((a, b) => b.effet - a.effet);
  const comp = liste(p.composition_score && String(p.composition_score).replace(/ · /g, " | "));
  return (
    <div className="grid g2" style={{ marginTop: 14 }}>
      <Card title={`${p.point_id} · ${zl(p.zone)} · ${p.point_type}`} sub={`Priorité ${fmt(p.priority_score, 1)} — rang ${p.priority_rank} — risque de rupture ${pct(p.p_rupture, 1)} le ${day(jour)}`}>
        <p className="muted">Composition du score : {comp.join(" · ") || "—"}.</p>
        <p className="muted">Volume habituel : {fcfa(p.volume_habituel_fcfa_j)} par jour · complétude des critères : {pct(p.completude)}.</p>
        {p.donnees_manquantes && <p className="muted">Données manquantes : {p.donnees_manquantes}.</p>}
        {p.observed_rupture != null && <p className="muted">Rupture réellement observée sur ce jour (jeu simulé) : <b>{p.observed_rupture ? "oui" : "non"}</b>.</p>}
        <h4 style={{ margin: "12px 0 4px" }}>Ce qui fait monter ou baisser le risque</h4>
        <State s={f}>{fac.length ? (
          <ResponsiveContainer width="100%" height={Math.max(160, 34 * fac.length)}>
            <BarChart data={fac} layout="vertical" margin={{ left: 10, right: 20 }}>
              <CartesianGrid horizontal={false} stroke="#eee" />
              <XAxis type="number" tickFormatter={(v) => (v > 0 ? "+" : "") + v} unit=" pt" />
              <YAxis type="category" dataKey="nom" width={230} tick={{ fontSize: 11 }} />
              <Tooltip formatter={(v) => [(v > 0 ? "+" : "") + fmt(v, 1) + " points de probabilité", "Effet"]} />
              <Bar dataKey="effet">{fac.map((x, i) => <Cell key={i} fill={x.effet > 0 ? RED : GREEN} />)}</Bar>
            </BarChart>
          </ResponsiveContainer>
        ) : <p className="muted">Pas d'explication enregistrée pour ce point et ce jour.</p>}</State>
      </Card>
      <Card title="Évolution du risque" sub="Probabilité de rupture prévue (orange) et ruptures observées (barres grises, jeu simulé)">
        <State s={s}>{s.data && (
          <ResponsiveContainer width="100%" height={300}>
            <ComposedChart data={s.data.serie.map((x) => ({ ...x, date: day(x.date) }))}>
              <CartesianGrid stroke="#eee" />
              <XAxis dataKey="date" tick={{ fontSize: 11 }} minTickGap={30} />
              <YAxis domain={[0, 1]} tickFormatter={(v) => Math.round(v * 100) + " %"} />
              <Tooltip formatter={(v, n) => [n === "Rupture observée" ? (v ? "oui" : "non") : pct(v, 1), n]} />
              <Legend />
              <Bar dataKey="observed_rupture" name="Rupture observée" fill={GREY} opacity={0.45} barSize={3} />
              <Area dataKey="p_rupture" name="Risque prévu" stroke={ORANGE} fill={ORANGE} fillOpacity={0.15} />
            </ComposedChart>
          </ResponsiveContainer>
        )}</State>
      </Card>
    </div>
  );
}

function Reco({ jour, h }) {
  const r = useApi("/api/liquidity/priorite/recommandations?" + qs({ jour, horizon: h }));
  const d = useApi("/api/liquidity/priorite/recommandations/dates");
  const rows = r.data || [];
  return (
    <>
      <div className="grid g4" style={{ marginBottom: 14 }}>
        <Kpi label="Rééquilibrages" value={fmt(rows.filter((x) => x.donor).length)} tone="ok" />
        <Kpi label="Réappro. externes" value={fmt(rows.filter((x) => !x.donor).length)} hint="aucun donneur voisin" />
        <Kpi label="Montant à transférer" value={fcfa(rows.reduce((a, x) => a + (x.amount_fcfa || 0), 0))} />
        <Kpi label="Volume évité" value={fcfa(rows.reduce((a, x) => a + (x.volume_evite_fcfa || 0), 0))} hint="estimation indicative" tone="blue" />
      </div>
      <Card title="Transferts proposés" sub="Receveur : risque de rupture ≥ 10 % · donneur : risque ≤ 3 %, voisin, il garde au moins 2 jours de retraits"
        right={rows.length ? <button className="tab" onClick={() => toCsv(rows, `OEMI_reequilibrage_${jour}.csv`)}><Icon nom="telecharger" size={15} /> Exporter (CSV)</button> : null}>
        <State s={r}>{rows.length ? (
          <Table rows={rows} max={100} cols={[
            { k: "recipient", l: "Point en tension" }, { k: "recipient_p", l: "Risque", num: true, f: (v) => pct(v) }, { k: "donor", l: "Donneur", f: (v) => v || "Réappro. externe" },
            { k: "distance_km", l: "Distance", num: true, f: (v) => (v == null ? "—" : fmt(v, 1) + " km") }, { k: "amount_fcfa", l: "Montant", num: true, f: fcfa },
            { k: "justification", l: "Pourquoi" }]} />
        ) : <p className="muted">Aucune recommandation pour cette date et cet horizon.
          {d.data?.length ? ` Dates avec recommandations : ${d.data.slice(0, 6).map((x) => day(x.date)).join(", ")}…` : ""}</p>}</State>
      </Card>
      <p className="muted" style={{ marginTop: 10 }}>Les distances sont à vol d'oiseau, les positions sont fictives, et le processus réel de transfert entre agents (plafonds, sécurité, réglementation) reste à valider avec Orange.</p>
    </>
  );
}

function Ips() {
  const z = useApi("/api/liquidity/ips-zones");
  const { rows, zones, derniere } = useMemo(() => {
    const m = {}, zs = new Set();
    (z.data || []).forEach((x) => { zs.add(x.zone); (m[x.semaine] ||= { semaine: x.semaine })[x.zone] = x.ips; });
    const dern = {};
    (z.data || []).forEach((x) => { dern[x.zone] = x; });
    return { rows: Object.values(m).sort((a, b) => a.semaine.localeCompare(b.semaine)), zones: [...zs], derniere: Object.values(dern) };
  }, [z.data]);
  const col = [ORANGE, BLUE, GREEN, GREY];
  return (
    <State s={z}>{z.data && (
      <>
        <div className="grid g3" style={{ marginBottom: 14 }}>
          {derniere.map((x) => <Kpi key={x.zone} label={`${zl(x.zone)} · semaine du ${x.semaine}`} value={fmt(x.ips, 1) + " / 100"} hint={`niveau ${x.niveau} · complétude ${pct(x.completude)}`} />)}
        </div>
        <Card title="Indice de potentiel de liquidité (IPS)" sub="Calendrier de campagne et intensité des retraits : les trois autres critères n'ont pas de données">
          <ResponsiveContainer width="100%" height={320}>
            <LineChart data={rows}><CartesianGrid stroke="#eee" /><XAxis dataKey="semaine" tick={{ fontSize: 11 }} minTickGap={40} /><YAxis domain={[0, 100]} /><Tooltip /><Legend formatter={zl} />
              {zones.map((k, i) => <Line key={k} dataKey={k} name={k} stroke={col[i % col.length]} dot={false} strokeWidth={2} />)}</LineChart>
          </ResponsiveContainer>
        </Card>
        {derniere[0]?.donnees_manquantes && <p className="muted" style={{ marginTop: 10 }}>Critères sans données : {derniere[0].donnees_manquantes}. Tant qu'ils manquent, la complétude de l'IPS reste limitée.</p>}
      </>
    )}</State>
  );
}

function Modele() {
  const m = useApi("/api/liquidity/modele");
  const j = (k) => { try { return JSON.parse(m.data?.[k] || "{}"); } catch { return {}; } };
  const pr = j("priority_meta"), ips = j("ips_meta"), rc = j("reco_meta");
  return (
    <State s={m}>{m.data && (
      <>
        <div className="grid g3" style={{ marginBottom: 14 }}>
          <Kpi label="Score de priorité" value={pr.version || "—"} hint={pr.weights ? Object.entries(pr.weights).map(([k, v]) => `${k} ${Math.round(v * 100)} %`).join(" · ") : ""} />
          <Kpi label="IPS" value={ips.version || "—"} hint={`${(ips.available_criteria || []).length} critères sur 5 disponibles`} />
          <Kpi label="Recommandations" value={rc.version || "—"} hint={rc.backtest ? `${fmt(rc.backtest["précision des receveurs"] * 100)} % de receveurs corrects` : ""} />
        </div>
        <Card title="Fiche de scoring" sub="Formule, poids, backtest et limites (document du modèle)"><pre style={{ whiteSpace: "pre-wrap", fontSize: 12.5 }}>{m.data.fiche_scoring_y5}</pre></Card>
        <div style={{ height: 14 }} />
        <Card title="Fiche de recommandations" sub="Règles de rééquilibrage, sensibilité et limites"><pre style={{ whiteSpace: "pre-wrap", fontSize: 12.5 }}>{m.data.fiche_reco_y6}</pre></Card>
      </>
    )}</State>
  );
}
