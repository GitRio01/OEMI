import React from "react";

export const Card = ({ title, sub, right, children, className = "" }) => (
  <section className={"card " + className}>
    {(title || right) && (
      <header className="card-h">
        <div><h3>{title}</h3>{sub && <p className="muted">{sub}</p>}</div>
        {right}
      </header>
    )}
    {children}
  </section>
);

export const Kpi = ({ label, value, hint, tone }) => (
  <div className={"kpi " + (tone || "")}>
    <span className="kpi-l">{label}</span>
    <strong className="kpi-v">{value}</strong>
    {hint && <span className="kpi-h">{hint}</span>}
  </div>
);

export const Synth = ({ children }) => (
  <div className="synth">⚠ {children || "Données synthétiques : issues d'une simulation, aucune donnée Orange réelle."}</div>
);

export function State({ s, children }) {
  if (s.loading) return <div className="state"><span className="spin" /> Chargement depuis la base…</div>;
  if (s.error) return <div className="state err"><b>Indisponible</b><br />{s.error}</div>;
  return children;
}

export const Select = ({ label, value, onChange, options }) => (
  <label className="field">
    <span>{label}</span>
    <select value={value ?? ""} onChange={(e) => onChange(e.target.value)}>
      {options.map((o) => (typeof o === "object" ? <option key={o.v} value={o.v}>{o.l}</option> : <option key={o} value={o}>{o}</option>))}
    </select>
  </label>
);

export const Table = ({ cols, rows, onRow, active, max = 200 }) => (
  <div className="table-wrap">
    <table>
      <thead><tr>{cols.map((c) => <th key={c.k} className={c.num ? "num" : ""}>{c.l}</th>)}</tr></thead>
      <tbody>
        {rows.slice(0, max).map((r, i) => (
          <tr key={i} className={(onRow ? "click " : "") + (active && active(r) ? "on" : "")} onClick={onRow ? () => onRow(r) : undefined}>
            {cols.map((c) => <td key={c.k} className={c.num ? "num" : ""}>{c.f ? c.f(r[c.k]) : r[c.k] ?? "—"}</td>)}
          </tr>
        ))}
      </tbody>
    </table>
  </div>
);

export const itlColor = (v) => (v >= 0.75 ? "#cd3c14" : v >= 0.5 ? "#ff7900" : v >= 0.25 ? "#ffb400" : "#32c832");

export const Slider = ({ label, value, min, max, step, onChange, fmtv }) => (
  <label className="field" style={{ minWidth: 220 }}>
    <span>{label} : <b style={{ color: "var(--ink)" }}>{fmtv ? fmtv(value) : value}</b></span>
    <input type="range" min={min} max={max} step={step} value={value} onChange={(e) => onChange(Number(e.target.value))} style={{ padding: 0, minWidth: 0 }} />
  </label>
);

export const Chip = ({ on, onClick, children }) => <button className={"tab " + (on ? "on" : "")} onClick={onClick}>{children}</button>;

export const toCsv = (rows, name) => {
  if (!rows.length) return;
  const k = Object.keys(rows[0]);
  const body = [k.join(";"), ...rows.map((r) => k.map((c) => String(r[c] ?? "").replace(/;/g, ",")).join(";"))].join("\n");
  const a = document.createElement("a");
  a.href = URL.createObjectURL(new Blob(["﻿" + body], { type: "text/csv;charset=utf-8" }));
  a.download = name; a.click();
};

const ICONES = {
  maison: '<path d="M3 11 12 4l9 7"/><path d="M5 10v10h14V10"/>',
  reseau: '<circle cx="12" cy="5" r="2"/><circle cx="5" cy="19" r="2"/><circle cx="19" cy="19" r="2"/><path d="M12 7v4M12 11l-6 6M12 11l6 6"/>',
  fleches: '<path d="M7 7h11l-3-3M17 17H6l3 3"/>',
  cloche: '<path d="M6 8a6 6 0 1 1 12 0c0 7 3 9 3 9H3s3-2 3-9"/><path d="M10 21a2 2 0 0 0 4 0"/>',
  billets: '<rect x="2" y="6" width="20" height="12" rx="2"/><circle cx="12" cy="12" r="3"/><path d="M6 10v4M18 10v4"/>',
  carte: '<path d="M9 4 3 6v14l6-2 6 2 6-2V4l-6 2-6-2z"/><path d="M9 4v14M15 6v14"/>',
  metro: '<rect x="5" y="3" width="14" height="14" rx="3"/><path d="M5 11h14M9 21l2-4M15 21l-2-4"/><circle cx="9" cy="14" r="0.5"/><circle cx="15" cy="14" r="0.5"/>',
  telephone: '<rect x="6" y="2" width="12" height="20" rx="2"/><path d="M11 18h2"/>',
  bouclier: '<path d="M12 3 4 6v6c0 5 3.5 8 8 9 4.5-1 8-4 8-9V6l-8-3z"/><path d="M9 12l2 2 4-4"/>',
  mairie: '<path d="M3 21h18M5 21V10l7-5 7 5v11"/><path d="M9 21v-6h6v6M12 9v2"/>',
  courbe: '<path d="M3 3v18h18"/><path d="M7 15l4-5 3 3 5-7"/>',
  sortie: '<path d="M9 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h4"/><path d="M16 17l5-5-5-5M21 12H9"/>',
};
export const Icon = ({ nom, size = 19 }) => (
  <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"
    dangerouslySetInnerHTML={{ __html: ICONES[nom] || "" }} />
);
