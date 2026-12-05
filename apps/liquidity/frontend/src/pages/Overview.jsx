import React from "react";
import { useApi, fmt, pct, day } from "../api.js";
import { Card, Kpi, State, Synth } from "../ui.jsx";

export default function Overview() {
  const o = useApi("/api/overview"), h = useApi("/api/health"), lm = useApi("/api/liquidity/metrics");
  return (
    <>
      <div className="page-h"><h1>Liquidité Orange Money</h1><p className="muted">Risque de rupture de cash en ville (ITL) et potentiel de liquidité en zone rurale (IPS).</p></div>
      <State s={o}>{o.data && (
        <>
          <div className="grid g4" style={{ marginBottom: 14 }}>
            <Kpi label="Zones pilotes" value={fmt(o.data.zones?.n)} hint={`${fmt(o.data.zones?.urbaines)} urbaines · ${fmt(o.data.zones?.rurales)} rurales`} />
            <Kpi label="Points Orange Money simulés" value={fmt(o.data.points_simules?.n)} hint={`${fmt(o.data.points_simules?.zones)} zones`} />
            <Kpi label="Transactions simulées" value={fmt(o.data.transactions_simulees?.n)} hint={`${day(o.data.transactions_simulees?.debut)} → ${day(o.data.transactions_simulees?.fin)}`} />
            <Kpi label="Taux de rupture simulé" value={o.data.transactions_simulees?.taux_rupture_pct != null ? o.data.transactions_simulees.taux_rupture_pct + " %" : "—"} tone="bad" hint="jours-points en rupture" />
          </div>
          <div className="grid g4" style={{ marginBottom: 14 }}>
            <Kpi label="Prévisions ITL" value={fmt(o.data.resultats?.itl_lignes)} hint="lignes point × jour × horizon" tone="ok" />
            <Kpi label="Scores IPS" value={fmt(o.data.resultats?.ips_lignes)} hint="localités rurales × semaine" tone="ok" />
          </div>
        </>
      )}</State>
      <Card title="Performance des modèles" sub="Jeu de test (données synthétiques)">
        <State s={lm}>{lm.data && <Perf m={lm.data} />}</State>
      </Card>
      <Card title="Base connectée" sub="Tables visibles avec le compte actuel">
        <State s={h}>{h.data && (
          <p className="muted">Base <b>{h.data.base}</b> · {h.data.tables.length} tables
            ({h.data.tables.filter((t) => t.schema === "resultats").length} dans <code>resultats</code>).</p>
        )}</State>
      </Card>
      <Synth>Les prévisions et scores (ITL, IPS) proviennent d'un monde simulé. Les données RGPH, OSM et WorldPop sont réelles.</Synth>
    </>
  );
}

function Perf({ m }) {
  const u = m.urbain_par_horizon || {};
  const h1 = u["1"] || {}, h7 = u["7"] || {};
  const w = (x) => (x?.modele?.WAPE != null ? pct(x.modele.WAPE, 1) : "—");
  const n = (x) => x?.["naif_J-7"]?.WAPE;
  return (
    <div className="grid g3">
      <Kpi label="Erreur cash-out J+1" value={w(h1)} hint="WAPE" />
      <Kpi label="Erreur cash-out J+7" value={w(h7)} hint={n(h7) != null ? "naïf : " + pct(n(h7), 1) : "WAPE"} />
      <Kpi label="Détection des ruptures" value={h1.AUC_ITL != null ? fmt(h1.AUC_ITL, 2) : "—"} hint="AUC" tone="ok" />
    </div>
  );
}
