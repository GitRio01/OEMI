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

export const itlColor = (v) => (v >= 0.75 ? "#C0392B" : v >= 0.5 ? "#E67E22" : v >= 0.25 ? "#F4C542" : "#3A9D5D");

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
