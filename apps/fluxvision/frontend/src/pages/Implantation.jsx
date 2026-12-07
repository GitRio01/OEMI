import React, { useState } from "react";
import { ResponsiveContainer, XAxis, YAxis, Tooltip, CartesianGrid, BarChart, Bar, Cell } from "recharts";
import { useApi, qs, fmt } from "../api.js";
import { Card, Kpi, State, Select, Table, Synth, Chip, toCsv } from "../ui.jsx";

const ORANGE = "#FF7900", GREEN = "#32c832", GREY = "#9AA0AA";
const NIVEAU = { fort: "Fort potentiel", moyen: "Potentiel moyen", sature: "Zone saturée" };
const COULEUR = { fort: ORANGE, moyen: "#FFB36B", sature: GREY, partiel: "#D9D9D9" };
const LIB = { telecoms_argent: "Télécoms et argent", sante: "Santé", beaute_coiffure: "Beauté et coiffure", automobile: "Automobile", restauration: "Restauration",
  artisanat_equipement: "Artisanat et équipement", habillement_bijoux: "Habillement et bijoux", services_personnels: "Services personnels", alimentation: "Alimentation" };
const lib = (f) => LIB[f] || f;

/** « Où s'implanter ? » : potentiel d'une activité dans une zone (vue v_potentiel_activite). Deux entrées : par zone ou par activité. */
export default function Implantation() {
  const [mode, setMode] = useState("zone");
  const [zone, setZone] = useState("");
  const [fam, setFam] = useState("");
  const zs = useApi("/api/metiers/zones");
  const fs = useApi("/api/implantation/familles");
  const zc = zone || zs.data?.[0]?.zone_code || "";
  const fc = fam || fs.data?.[0]?.famille || "";
  const d = useApi(mode === "zone" ? (zc ? "/api/implantation?" + qs({ zone_code: zc }) : null) : (fc ? "/api/implantation?" + qs({ famille: fc }) : null));
  const u = d.data?.resultats || [];
  const data = u.map((r) => ({ nom: mode === "zone" ? lib(r.famille) : r.sous_prefecture, potentiel: Number(r.potentiel), niveau: r.couverture === "PARTIELLE" ? "partiel" : r.niveau }));
  const partielle = u.some((r) => r.couverture === "PARTIELLE");
  const cols = mode === "zone"
    ? [{ k: "famille", l: "Activité", f: lib }, { k: "potentiel", l: "Potentiel", f: (v) => fmt(v, 0) }, { k: "niveau", l: "Niveau", f: (v) => NIVEAU[v] || v },
       { k: "n_lieux", l: "Lieux recensés", f: fmt }, { k: "lieux_attendus", l: "Lieux attendus", f: (v) => fmt(v, 0) }, { k: "lieux_manquants", l: "Manquants", f: (v) => fmt(v, 0) }, { k: "couverture", l: "Recensement" }]
    : [{ k: "sous_prefecture", l: "Zone" }, { k: "potentiel", l: "Potentiel", f: (v) => fmt(v, 0) }, { k: "niveau", l: "Niveau", f: (v) => NIVEAU[v] || v },
       { k: "population", l: "Population", f: fmt }, { k: "n_lieux", l: "Lieux recensés", f: fmt }, { k: "lieux_manquants", l: "Manquants", f: (v) => fmt(v, 0) }, { k: "couverture", l: "Recensement" }];
  const fort = u.filter((r) => r.niveau === "fort").length;
  return (
    <>
      <div className="filters">
        <Chip on={mode === "zone"} onClick={() => setMode("zone")}>Je choisis une zone</Chip>
        <Chip on={mode === "famille"} onClick={() => setMode("famille")}>Je choisis une activité</Chip>
        {mode === "zone"
          ? <Select label="Zone" value={zc} onChange={setZone} options={(zs.data || []).map((r) => ({ v: r.zone_code, l: r.commune }))} />
          : <Select label="Activité" value={fc} onChange={setFam} options={(fs.data || []).map((r) => ({ v: r.famille, l: lib(r.famille) }))} />}
        <Chip on={false} onClick={() => toCsv(u, "implantation.csv")}>Exporter CSV</Chip>
      </div>
      <State s={d}>{d.data && (
        <>
          <Synth>Score d'espace de marché fondé sur la population réelle (RGPH 2021), les lieux recensés et un usage simulé. Ce n'est pas une prévision de rentabilité.</Synth>
          <div className="state" style={{ marginBottom: 12 }}>{d.data.note}</div>
          <div className="grid g4" style={{ marginBottom: 12 }}>
            <Kpi label={mode === "zone" ? "Activités à fort potentiel" : "Zones à fort potentiel"} value={fmt(fort)} hint={`sur ${u.length} analysées`} />
            <Kpi label="Meilleur choix" value={u[0] ? (mode === "zone" ? lib(u[0].famille) : u[0].sous_prefecture) : "-"} hint={u[0] ? `potentiel ${fmt(u[0].potentiel, 0)} / 100` : ""} />
            {partielle && <Kpi label="Recensement" value="Partiel" hint="potentiel probablement surestimé" />}
          </div>
          <Card title={mode === "zone" ? "Potentiel par activité (0 à 100)" : "Potentiel par zone (0 à 100)"}>
            <ResponsiveContainer width="100%" height={Math.max(220, data.length * 28)}>
              <BarChart data={data} layout="vertical" margin={{ left: 110 }}><CartesianGrid strokeDasharray="3 3" /><XAxis type="number" domain={[0, 100]} /><YAxis type="category" dataKey="nom" width={130} /><Tooltip />
                <Bar dataKey="potentiel">{data.map((r, i) => <Cell key={i} fill={COULEUR[r.niveau] || GREY} />)}</Bar></BarChart>
            </ResponsiveContainer>
          </Card>
          <Card title="Détail" sub="Barres grises claires : recensement partiel, potentiel à confirmer. Lieux attendus = référence de la ville pour 1 000 habitants, ajustée de la population et de l'usage de la zone."><Table cols={cols} rows={u} max={100} /></Card>
        </>
      )}</State>
    </>
  );
}
