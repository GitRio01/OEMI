import React from "react";
import { useApi, fmt, pct, day } from "../api.js";
import { Card, Kpi, State, Synth } from "../ui.jsx";

export default function Overview() {
  const o = useApi("/api/overview"), h = useApi("/api/health"), fm = useApi("/api/flux/metrics");
  return (
    <>
      <div className="page-h"><h1>Flux Vision adapté</h1><p className="muted">Fréquentation redressée du multi-SIM, prévision à 14 jours et indice d'activité économique (Abidjan).</p></div>
      <State s={o}>{o.data && (
        <div className="grid g4" style={{ marginBottom: 14 }}>
          <Kpi label="Estimations de flux" value={fmt(o.data.flux?.n)} hint="lignes hexagone × jour" tone="ok" />
          <Kpi label="Période couverte" value={o.data.flux?.debut ? day(o.data.flux.debut) : "—"} hint={o.data.flux?.fin ? "jusqu'au " + day(o.data.flux.fin) : ""} />
        </div>
      )}</State>
      <Card title="Performance du redressement" sub="Redressement et prévision à 14 jours (données synthétiques)">
        <State s={fm}>{fm.data && <FluxPerf m={fm.data} />}</State>
      </Card>
      <Card title="Base connectée" sub="Tables visibles avec le compte actuel">
        <State s={h}>{h.data && (
          <p className="muted">Base <b>{h.data.base}</b> · {h.data.tables.length} tables
            ({h.data.tables.filter((t) => t.schema === "resultats").length} dans <code>resultats</code>).</p>
        )}</State>
      </Card>
      <Synth>Les flux de population proviennent d'un monde simulé : aucune donnée Orange réelle, aucune donnée individuelle.</Synth>
    </>
  );
}

function FluxPerf({ m }) {
  const red = m.redressement || {};
  const k = Object.keys(red);
  const best = k.find((x) => /redressement ia|adapt/i.test(x)) || k[k.length - 1];
  const france = k.find((x) => /france/i.test(x)) || k[0];
  return (
    <div className="grid g3">
      <Kpi label="Erreur méthode France" value={pct(red[france]?.MAPE, 0)} hint="MAPE par hexagone" tone="bad" />
      <Kpi label="Erreur redressement adapté" value={pct(red[best]?.MAPE, 1)} hint="MAPE par hexagone" tone="ok" />
      <Kpi label="Anomalies détectées" value={m.anomalies ? `${m.anomalies.detectees} / ${m.anomalies.anomalies_injectees}` : "—"} hint="événements simulés" />
    </div>
  );
}
