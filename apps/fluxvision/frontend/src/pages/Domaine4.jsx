import React, { useEffect, useMemo, useState } from "react";
import { ResponsiveContainer, LineChart, Line, BarChart, Bar, XAxis, YAxis, Tooltip, CartesianGrid, Legend, Cell, ReferenceLine } from "recharts";
import { useApi, qs, fmt, fcfa, day } from "../api.js";
import { Card, Kpi, State, Select, Table, Synth, Chip, toCsv } from "../ui.jsx";
import Map from "../Map.jsx";

const ORANGE = "#FF7900", BLUE = "#1a7fb5", GREEN = "#32c832", GREY = "#9AA0AA", ROUGE = "#cd3c14";
const ramp = (x) => { const a = [255, 241, 229], b = [179, 71, 0]; x = Math.max(0, Math.min(1, x || 0));
  return `rgb(${a.map((c, i) => Math.round(c + (b[i] - c) * x)).join(",")})`; };
const rampBleu = (x) => { const a = [232, 242, 250], b = [16, 70, 140]; x = Math.max(0, Math.min(1, x || 0));
  return `rgb(${a.map((c, i) => Math.round(c + (b[i] - c) * x)).join(",")})`; };

/** Jour de travail commun aux écrans : borné aux dates disponibles dans la base. */
function useJour(dates) {
  const [jour, setJour] = useState("2026-09-15");
  useEffect(() => { if (dates && (jour < day(dates.min) || jour > day(dates.max))) setJour(day(dates.max)); }, [dates]);
  return [jour, setJour];
}

const SelJour = ({ jour, setJour, dates }) => (
  <label className="field"><span>Jour</span><input type="date" value={jour} min={day(dates?.min)} max={day(dates?.max)} onChange={(e) => setJour(e.target.value)} /></label>
);

const Avertissement = ({ d }) => {
  if (!d) return null;
  const t = d.detail || {};
  const manque = [];
  if (!d.points_om) manque.push(<span key="p">Aucun point Orange Money n'est rattaché à la zone étudiée
    {t.neon != null ? ` (Neon : ${t.neon} point(s) lu(s), hors zone)` : t.erreur_neon ? ` (lecture Neon impossible : ${t.erreur_neon})` : ""}
    {t.csv != null ? `, fichier d'Abidjan de Liquidity OM : ${t.csv} point(s)` : ""} : l'offre est alors mesurée avec les banques/ATM d'OpenStreetMap seulement. </span>);
  if (!d.osm) manque.push(<span key="o">Aucun lieu OpenStreetMap n'est lisible (<code>lieux_osm</code>) : commerces et banques/ATM non comptés. </span>);
  else if (!t.n_commerces) manque.push(<span key="c">Aucun commerce OpenStreetMap n'est rattaché à la zone : le critère « faible concurrence » est neutre. </span>);
  return manque.length ? <div className="synth">{manque}Les écarts demande/offre et les opportunités sont à lire avec prudence.</div> : null;
};

// ================================================================= Économie locale
export function EcoLocale({ dates, iae }) {
  const [jour, setJour] = useJour(dates);
  const [commune, setCommune] = useState(""), [vue, setVue] = useState("besoin");
  const r = useApi(jour ? "/api/eco/local?" + qs({ jour }) : null);
  const D = r.data;
  const sel = D?.communes.find((c) => c.commune === commune);   // commune choisie : les chiffres clés suivent ce choix
  const communes = useMemo(() => (D?.communes || []).map((c) => c.commune).sort(), [D]);
  const hex = useMemo(() => (D?.hexagones || []).filter((h) => !commune || h.commune === commune), [D, commune]);
  const lay = useMemo(() => {
    const cfg = {
      besoin: [(h) => h.besoin / 100, ramp, (h) => `<b>${h.commune}</b><br>Tension demande/offre : ${fmt(h.besoin)} / 100<br>Transactions OM/j : ${fmt(h.demande_om)}<br>Points OM + banques/ATM : ${fmt(h.n_points_om + h.n_services_fin)}`],
      opportunite: [(h) => h.score_opportunite / 100, rampBleu, (h) => `<b>${h.commune}</b><br>Opportunité commerçant : ${fmt(h.score_opportunite)} / 100<br>Personnes présentes : ${fmt(h.estim_recalibree)}<br>Commerces recensés : ${fmt(h.n_commerces)}`],
      activite: [(h) => h.indice_activite / 100, ramp, (h) => `<b>${h.commune}</b><br>Indice d'activité Orange Money : ${fmt(h.indice_activite)} / 100`],
    }[vue];
    return [{ type: "hexes", data: hex, color: (h) => cfg[1](cfg[0](h)), tip: cfg[2] }];
  }, [hex, vue]);
  const sousEq = (D?.sous_equipes || []).filter((h) => !commune || h.commune === commune);
  const opp = (D?.opportunites || []).filter((h) => !commune || h.commune === commune);
  const col = [{ k: "commune", l: "Commune" }, { k: "h3", l: "Hexagone (H3)" }];
  return (
    <>
      <div className="filters">
        <SelJour jour={jour} setJour={setJour} dates={dates} />
        <Select label="Commune" value={commune} onChange={setCommune} options={[{ v: "", l: "Toutes" }, ...communes.map((c) => ({ v: c, l: c }))]} />
      </div>
      <State s={r}>{D && (
        <>
          <Avertissement d={D.disponibilite} />
          <div className="grid g4" style={{ marginBottom: 14 }}>
            {sel ? (
              <>
                <Kpi label={"Activité Orange Money — " + sel.commune} value={`${fmt(sel.score_activite)} / 100`} hint={`rang ${sel.rang_activite} sur ${D.kpi.communes}`} tone="ok" />
                <Kpi label="Personnes présentes" value={fmt(sel.presence)} hint={`${fmt(sel.hex_publies)} hexagones analysés (${fmt(sel.hex_total - sel.hex_publies)} masqués)`} tone="blue" />
                <Kpi label="Hexagones sous-équipés" value={fmt(sel.hex_sous_equipes)} hint={`sur ${fmt(sel.hex_publies)} ; tension ≥ ${D.seuil_besoin}`} tone="bad" />
                <Kpi label="Points de service" value={fmt(sel.n_points_om + sel.n_services_fin)} hint={`${fmt(sel.points_pour_10000, 1)} pour 10 000 pers. · ${fmt(sel.n_commerces)} commerces`} />
              </>
            ) : (
              <>
                <Kpi label="Commune la plus active" value={D.kpi.commune_plus_active || "—"} hint="score d'activité Orange Money" tone="ok" />
                <Kpi label="Hexagones analysés" value={fmt(D.kpi.hex_publies)} hint={`${fmt(D.kpi.hex_masques)} masqués (< 50 pers.)`} tone="blue" />
                <Kpi label="Hexagones sous-équipés" value={fmt(D.kpi.hex_sous_equipes)} hint={`tension demande/offre ≥ ${D.seuil_besoin}`} tone="bad" />
                <Kpi label="Communes" value={fmt(D.kpi.communes)} />
              </>
            )}
          </div>
          <div className="grid g2">
            <Card title="Score d'activité Orange Money par commune" sub="0-100 : 60 % paiements marchands + 40 % volume, rang centile, pondéré par la présence"
              right={<button className="tab" onClick={() => toCsv(D.communes.map((c) => ({ commune: c.commune, score_activite: Math.round(c.score_activite), paiements_pour_1000: c.paiements_pour_1000?.toFixed(1), volume_om_fcfa: Math.round(c.volume_om), points_pour_10000: c.points_pour_10000?.toFixed(1) })), "score_activite_communes.csv")}>⬇ CSV</button>}>
              <ResponsiveContainer width="100%" height={Math.max(260, 30 * D.communes.length)}>
                <BarChart data={D.communes} layout="vertical" margin={{ left: 30 }}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#8884" /><XAxis type="number" domain={[0, 100]} /><YAxis type="category" dataKey="commune" width={90} />
                  <Tooltip formatter={(v) => fmt(v)} />
                  <Bar dataKey="score_activite" name="Score d'activité" cursor="pointer" onClick={(c) => setCommune(c.commune === commune ? "" : c.commune)}>{D.communes.map((c) => <Cell key={c.commune} fill={c.commune === commune ? BLUE : ORANGE} />)}</Bar>
                </BarChart>
              </ResponsiveContainer>
            </Card>
            <Card title="Équipement en points de service" sub="Points Orange Money, banques/ATM, commerces OSM · cliquer une ligne pour filtrer la commune">
              <Table rows={D.communes} active={(c) => c.commune === commune} onRow={(c) => setCommune(c.commune === commune ? "" : c.commune)} cols={[{ k: "commune", l: "Commune" }, { k: "n_points_om", l: "Points OM", num: true, f: fmt },
                { k: "n_services_fin", l: "Banques/ATM", num: true, f: fmt }, { k: "n_commerces", l: "Commerces", num: true, f: fmt }, { k: "points_pour_10000", l: "Pour 10 000 pers.", num: true, f: (v) => fmt(v, 1) },
                { k: "hex_sous_equipes", l: "Hex. sous-équipés", num: true, f: fmt }]} />
            </Card>
          </div>
          <Card title="Carte des hexagones" sub="Chaque hexagone ≈ 0,74 km² ; aucun hexagone de moins de 50 personnes n'est affiché">
            <div className="tabs">
              <Chip on={vue === "besoin"} onClick={() => setVue("besoin")}>Zones sous-équipées</Chip>
              <Chip on={vue === "opportunite"} onClick={() => setVue("opportunite")}>Opportunités commerçant</Chip>
              <Chip on={vue === "activite"} onClick={() => setVue("activite")}>Activité Orange Money</Chip>
            </div>
            <Map center={[5.35, -4.02]} zoom={11} layers={lay} height={460} />
          </Card>
          <div className="grid g2">
            <Card title="Zones sous-équipées en points de service" sub="Forte demande Orange Money (retraits + paiements) face à peu de points : où ouvrir un point ou renforcer la liquidité"
              right={<button className="tab" onClick={() => toCsv(sousEq, "zones_sous_equipees.csv")}>⬇ CSV</button>}>
              <Table rows={sousEq} max={12} cols={[...col, { k: "besoin", l: "Tension", num: true, f: fmt }, { k: "demande_om", l: "Transactions OM/j", num: true, f: fmt },
                { k: "n_points_om", l: "Points OM", num: true, f: fmt }, { k: "n_services_fin", l: "Banques/ATM", num: true, f: fmt }]} />
            </Card>
            <Card title="Classement des opportunités pour un commerçant" sub="40 % fréquentation + 30 % paiements par Orange Money + 30 % faible concurrence (commerces OSM)"
              right={<button className="tab" onClick={() => toCsv(opp, "opportunites_commercants.csv")}>⬇ CSV</button>}>
              <Table rows={opp} max={12} cols={[...col, { k: "score_opportunite", l: "Score", num: true, f: fmt }, { k: "estim_recalibree", l: "Personnes", num: true, f: fmt },
                { k: "n_commerces", l: "Commerces", num: true, f: fmt }]} />
            </Card>
          </div>
        </>
      )}</State>
      {iae}
      <Synth>Activité Orange Money et présences simulées. Les scores sont des rangs relatifs entre hexagones et communes du jour, pas des montants garantis ; l'offre OSM dépend de la complétude de la carte.</Synth>
    </>
  );
}

// ================================================================= Collectivité
const csvCommunes = (cs) => cs.map((c) => ({
  commune: c.commune, personnes_presentes: Math.round(c.presence), residents: Math.round(c.residents), navetteurs: Math.round(c.navetteurs), visiteurs: Math.round(c.visiteurs),
  population_rgph_2021: c.population_rgph ?? "", score_activite: Math.round(c.score_activite), volume_om_fcfa: Math.round(c.volume_om),
  points_om: c.n_points_om, banques_atm: c.n_services_fin, points_pour_10000: c.points_pour_10000?.toFixed(1), hexagones_sous_equipes: c.hex_sous_equipes,
  besoins: (c.besoins || []).join(" | "),
}));

export function Collectivite({ dates }) {
  const [jour, setJour] = useJour(dates);
  const [sel, setSel] = useState("");
  const r = useApi(jour ? "/api/eco/collectivite?" + qs({ jour }) : null);
  const D = r.data;
  const cur = D?.communes.find((c) => c.commune === sel) || D?.communes[0];
  const serie = useApi(cur ? "/api/flux/serie?" + qs({ commune: cur.commune }) : null);
  return (
    <>
      <div className="filters">
        <SelJour jour={jour} setJour={setJour} dates={dates} />
        <Select label="Commune" value={cur?.commune} onChange={setSel} options={(D?.communes || []).map((c) => c.commune)} />
        <button className="tab" onClick={() => toCsv(csvCommunes(D.communes), `synthese_collectivites_${jour}.csv`)} disabled={!D}>⬇ Exporter toutes les communes (CSV)</button>
        <button className="tab" onClick={() => window.print()}>🖨 Imprimer / PDF</button>
      </div>
      <State s={r}>{D && cur && (
        <>
          <Avertissement d={D.disponibilite} />
          <Card title={"Synthèse — " + cur.commune} sub={"Jour du " + jour + " · à destination des élus et services techniques"}>
            <div className="grid g4">
              <Kpi label="Population présente" value={fmt(cur.presence)} hint={cur.population_rgph ? `RGPH 2021 : ${fmt(cur.population_rgph)} hab.` : "RGPH non rapproché"} tone="blue" />
              <Kpi label="Activité économique" value={`${fmt(cur.score_activite)} / 100`} hint={`rang ${cur.rang_activite} sur ${D.communes.length}`} tone="ok" />
              <Kpi label="Volume Orange Money / jour" value={fcfa(cur.volume_om)} hint={`${fmt(cur.paiements_pour_1000, 1)} paiements marchands pour 1 000 pers.`} />
              <Kpi label="Points de service" value={fmt(cur.n_points_om + cur.n_services_fin)} hint={`${fmt(cur.points_pour_10000, 1)} pour 10 000 pers.`} tone={cur.hex_sous_equipes ? "bad" : "ok"} />
            </div>
          </Card>
          <div className="grid g2">
            <Card title="Besoins en services identifiés" sub="Règles transparentes appliquées aux indicateurs ci-contre">
              <ul style={{ lineHeight: 1.8, margin: 0, paddingLeft: 18 }}>{cur.besoins.map((b) => <li key={b}>{b}</li>)}</ul>
              <p className="muted" style={{ marginTop: 10 }}>
                {fmt(cur.hex_sous_equipes)} hexagone(s) sous-équipé(s) sur {fmt(cur.hex_publies)} publiables ({fmt(cur.hex_total - cur.hex_publies)} masqué(s) pour confidentialité).
                Part de navetteurs : {fmt(cur.part_navetteurs)} %.
              </p>
            </Card>
            <Card title="Qui est présent ?" sub="Répartition de la population présente (jour choisi)">
              <ResponsiveContainer width="100%" height={220}>
                <BarChart data={[{ n: "Résidents", v: cur.residents }, { n: "Navetteurs", v: cur.navetteurs }, { n: "Visiteurs", v: cur.visiteurs }, { n: "Transfrontaliers", v: cur.transfrontaliers }]}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#8884" /><XAxis dataKey="n" /><YAxis tickFormatter={fmt} /><Tooltip formatter={(v) => fmt(v)} />
                  <Bar dataKey="v" name="Personnes" fill={ORANGE} />
                </BarChart>
              </ResponsiveContainer>
            </Card>
          </div>
          <Card title="Fréquentation dans le temps" sub="Population présente estimée (redressée) et présence de référence simulée">
            <State s={serie}>{serie.data && (
              <ResponsiveContainer width="100%" height={260}>
                <LineChart data={serie.data}><CartesianGrid strokeDasharray="3 3" stroke="#8884" /><XAxis dataKey="date" tickFormatter={(v) => String(v).slice(5, 10)} minTickGap={40} /><YAxis tickFormatter={fmt} />
                  <Tooltip formatter={(v) => fmt(v)} /><Legend />
                  <Line dataKey="presence_estimee" name="Estimée" stroke={ORANGE} dot={false} strokeWidth={2} /><Line dataKey="presence_reelle" name="Référence simulée" stroke={GREY} dot={false} strokeDasharray="4 3" /></LineChart>
              </ResponsiveContainer>
            )}</State>
          </Card>
          <Card title="Toutes les communes" sub="Cliquer une ligne pour afficher sa synthèse">
            <Table rows={D.communes} onRow={(c) => setSel(c.commune)} active={(c) => c.commune === cur.commune}
              cols={[{ k: "commune", l: "Commune" }, { k: "presence", l: "Présents", num: true, f: fmt }, { k: "population_rgph", l: "RGPH 2021", num: true, f: fmt },
                { k: "score_activite", l: "Activité", num: true, f: fmt }, { k: "volume_om", l: "Volume OM/j", num: true, f: fcfa },
                { k: "points_pour_10000", l: "Points / 10 000", num: true, f: (v) => fmt(v, 1) }, { k: "hex_sous_equipes", l: "Hex. sous-éq.", num: true, f: fmt }]} />
          </Card>
        </>
      )}</State>
      <Synth>Données simulées, agrégées par hexagone (seuil de 50 personnes). La population de référence (RGPH 2021, ANStat) est réelle ; la population présente varie selon l'heure et le jour.</Synth>
    </>
  );
}

// ================================================================= Validation
const pc = (v, d = 1) => (v == null ? "—" : fmt(100 * v, d) + " %");
const Err = ({ b }) => <div className="state err"><b>Indisponible</b><br />{b.erreur}</div>;

export function Validation() {
  const v = useApi("/api/eco/validation");
  return (
    <State s={v}>{v.data && (() => {
      const { prevision: P, redressement: R, externe: X, ordre_grandeur: O, sources: S } = v.data;
      return (
        <>
          <div className="grid g4" style={{ marginBottom: 14 }}>
            <Kpi label="Prévision à 14 jours" value={P?.erreur ? "—" : pc(P.mape_modele)} hint={P?.erreur ? "" : `erreur moyenne (MAPE) ; naïve ${pc(P.mape_naif)}`} tone="ok" />
            <Kpi label="Redressement multi-SIM" value={R?.erreur ? "—" : pc(R.mape_redresse)} hint={R?.erreur ? "" : `méthode France : ${pc(R.mape_france, 0)}`} tone="ok" />
            <Kpi label="Rang des communes vs RGPH 2021" value={X?.ok ? fmt(X.spearman, 2) : "—"} hint={X?.ok ? `corrélation de Spearman, ${X.n_communes} communes` : "non calculable"} tone={X?.ok ? "blue" : "bad"} />
            <Kpi label="Gain sur la prévision naïve" value={P?.erreur ? "—" : pc(P.gain, 0)} hint="réduction de l'erreur" />
          </div>
          <div className="grid g2">
            <Card title="Prévision vs observé" sub="Courbe de validation : fréquentation totale observée, prévue à 14 jours et prévision naïve">
              {P?.erreur ? <Err b={P} /> : (
                <ResponsiveContainer width="100%" height={300}>
                  <LineChart data={P.serie}><CartesianGrid strokeDasharray="3 3" stroke="#8884" /><XAxis dataKey="date" tickFormatter={(x) => String(x).slice(5, 10)} minTickGap={40} /><YAxis tickFormatter={(x) => fmt(x / 1000) + " k"} domain={["auto", "auto"]} />
                    <Tooltip formatter={(x) => fmt(x)} /><Legend />
                    <Line dataKey="observe" name="Observé" stroke="#111" dot={false} strokeWidth={2} /><Line dataKey="prevu" name="Prévu (modèle)" stroke={ORANGE} dot={false} strokeWidth={2} />
                    <Line dataKey="naif" name="Naïf (J-14)" stroke={GREY} dot={false} strokeDasharray="4 3" /></LineChart>
                </ResponsiveContainer>
              )}
            </Card>
            <Card title="Estimation de présence vs référence" sub="Présence redressée, méthode France et présence de référence de la simulation">
              {R?.erreur ? <Err b={R} /> : (
                <ResponsiveContainer width="100%" height={300}>
                  <LineChart data={R.serie}><CartesianGrid strokeDasharray="3 3" stroke="#8884" /><XAxis dataKey="date" tickFormatter={(x) => String(x).slice(5, 10)} minTickGap={40} /><YAxis tickFormatter={(x) => fmt(x / 1e6, 1) + " M"} domain={["auto", "auto"]} />
                    <Tooltip formatter={(x) => fmt(x)} /><Legend />
                    <Line dataKey="presence_reelle" name="Référence simulée" stroke="#111" dot={false} strokeWidth={2} /><Line dataKey="estim_recalibree" name="Redressée (adaptée)" stroke={ORANGE} dot={false} strokeWidth={2} />
                    <Line dataKey="estim_france" name="Méthode France" stroke={GREY} dot={false} strokeDasharray="4 3" /></LineChart>
                </ResponsiveContainer>
              )}
              <p className="muted" style={{ marginTop: 8 }}>⚠ La référence est la vérité du monde simulé : elle prouve que la méthode fonctionne, pas qu'elle est exacte sur le terrain.</p>
            </Card>
          </div>
          <Card title="Contrôle externe sur données publiques réelles : recensement RGPH 2021 (ANStat)" sub="La population résidente estimée doit classer les communes comme le recensement">
            {X?.erreur ? <Err b={X} /> : !X.ok ? (
              <div className="state err"><b>Rapprochement impossible.</b> {X.message}{X.non_rapprochees?.length ? <> Communes sans correspondance : {X.non_rapprochees.join(", ")}.</> : null}</div>
            ) : (
              <div className="grid g2">
                <div>
                  <ResponsiveContainer width="100%" height={Math.max(240, 30 * X.communes.length)}>
                    <BarChart data={[...X.communes].sort((a, b) => b.population_rgph - a.population_rgph)} layout="vertical" margin={{ left: 30 }}>
                      <CartesianGrid strokeDasharray="3 3" stroke="#8884" /><XAxis type="number" tickFormatter={(x) => fmt(x / 1000) + " k"} /><YAxis type="category" dataKey="commune" width={90} />
                      <Tooltip formatter={(x) => fmt(x)} /><Legend />
                      <Bar dataKey="population_rgph" name="RGPH 2021" fill={BLUE} /><Bar dataKey="residents_moy" name="Résidents présents estimés (moy./jour)" fill={ORANGE} />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
                <div>
                  <p className="muted" style={{ lineHeight: 1.6 }}>{X.lecture}</p>
                  <p>Corrélation des rangs : <b>{fmt(X.spearman, 2)}</b> · rapport médian estimé / RGPH : <b>{fmt(X.ratio_median, 2)}</b>
                    {X.non_rapprochees.length ? <> · sans correspondance : {X.non_rapprochees.join(", ")}</> : null}</p>
                  <Table rows={X.communes} cols={[{ k: "commune", l: "Commune" }, { k: "population_rgph", l: "RGPH 2021", num: true, f: fmt }, { k: "residents_moy", l: "Estimé/j", num: true, f: fmt }, { k: "ratio", l: "Rapport", num: true, f: (x) => fmt(x, 2) }]} />
                </div>
              </div>
            )}
          </Card>
          <Card title="Ordre de grandeur national : chiffres publics BCEAO et ARTCI" sub="Le monde simulé est-il à la bonne échelle par rapport à la Côte d'Ivoire réelle ?">
            {O?.erreur ? <Err b={O} /> : !O?.controles?.length ? <div className="state err">Contrôle non calculable (références, volume simulé ou population manquants).</div> : (
              <>
                <div className="table-wrap" style={{ maxHeight: "none" }}><table className="sources">
                  <thead><tr><th>Contrôle</th><th className="num">Simulé</th><th className="num">Référence publique</th><th className="num">Rapport</th><th>Lecture</th></tr></thead>
                  <tbody>{O.controles.map((c) => (
                    <tr key={c.nom}>
                      <td><b>{c.nom}</b><br /><small className="muted">{c.unite}</small></td>
                      <td className="num">{c.simule == null ? "—" : fmt(c.simule)}</td>
                      <td className="num">{fmt(c.reference, c.reference < 100 ? 2 : 0)}</td>
                      <td className="num">{c.rapport == null ? "—" : <span className={"etat " + (c.plausible ? "ok" : "ko")}>× {fmt(c.rapport, 2)}</span>}</td>
                      <td><small>{c.lecture}</small></td>
                    </tr>))}
                  </tbody>
                </table></div>
                <p className="muted" style={{ marginTop: 10 }}>
                  Références lues dans : <b>{O.origine}</b> ({O.references.length} chiffres nationaux, source et page indiquées dans le fichier <code>indicateurs_externes.csv</code>).
                  Les chiffres ARTCI et Global Findex sont relayés par la presse : à re-vérifier dans le document d'origine avant publication.
                </p>
                <details><summary>Voir les chiffres nationaux utilisés</summary>
                  <Table rows={O.references} cols={[{ k: "indicateur", l: "Indicateur" }, { k: "annee", l: "Année" }, { k: "valeur", l: "Valeur", num: true, f: (x) => fmt(x, x < 100 ? 1 : 0) }]} />
                </details>
              </>
            )}
          </Card>
          <Card title="Erreur par commune" sub="Prévision (modèle vs naïve) et redressement (adapté vs France), en % d'erreur moyenne">
            <Table rows={(R?.communes || []).map((c) => ({ ...c, ...((P?.communes || []).find((p) => p.commune === c.commune) || {}) }))}
              cols={[{ k: "commune", l: "Commune" }, { k: "mape_modele", l: "Prévision (modèle)", num: true, f: pc }, { k: "mape_naif", l: "Prévision naïve", num: true, f: pc },
                { k: "mape_redresse", l: "Redressement adapté", num: true, f: pc }, { k: "mape_france", l: "Méthode France", num: true, f: pc }]} />
          </Card>
          <Card title="Quelles données réelles ou publiques pour valider ?" sub="État de chaque source pour ce projet"
            right={<button className="tab" onClick={() => toCsv(S.map((s) => ({ source: s.source, usage: s.usage, etat: s.etat, table: s.dans_neon, licence: s.licence, url: s.url })), "sources_validation.csv")}>⬇ CSV</button>}>
            <div className="table-wrap"><table>
              <thead><tr><th>Source</th><th>Rôle dans la validation</th><th>État</th><th>Licence</th></tr></thead>
              <tbody>{S.map((s) => (
                <tr key={s.source}>
                  <td>{s.url ? <a href={s.url} target="_blank" rel="noreferrer">{s.source}</a> : s.source}<br /><small className="muted">{s.dans_neon}</small></td>
                  <td>{s.usage}</td>
                  <td><span className={"etat " + (/Utilisée|Disponible/.test(s.etat) ? "ok" : /Non/.test(s.etat) ? "ko" : "att")}>{s.etat}</span></td>
                  <td><small>{s.licence}</small></td>
                </tr>))}
              </tbody>
            </table></div>
          </Card>
          <Synth>Aucun jeu public ne mesure la fréquentation fine ni l'activité Orange Money par commune : les sources publiques valident la population et l'ordre de grandeur. La validation finale exige les données agrégées Orange réelles (autorisation écrite, loi 2013-450).</Synth>
        </>
      );
    })()}</State>
  );
}
