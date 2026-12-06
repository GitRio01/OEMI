import React, { useState } from "react";
import Overview from "./pages/Overview.jsx";
import Liquidity from "./pages/Liquidity.jsx";
import Priorite from "./pages/Priorite.jsx";

const PAGES = [
  ["priorite", "▲", "Priorité & rééquilibrage", Priorite],           // modèle de Yeo : référence
  ["overview", "◉", "Vue d'ensemble", Overview],
  ["liquidity", "◈", "Ancienne version (modèle de Bony)", Liquidity],
];

const SOUS_PLATEFORME = /^\/(liquidity|fluxvision)(\/|$)/.test(location.pathname);   // false si l'application tourne seule

export default function App() {
  const [page, setPage] = useState(() => location.hash.slice(1) || "priorite");
  const go = (p) => { setPage(p); location.hash = p; scrollTo(0, 0); };
  const Cur = (PAGES.find((p) => p[0] === page) || PAGES[0])[3];
  return (
    <div className="layout">
      <aside className="side">
        <div className="brand"><div className="logo">OEMI</div><div><b>Liquidité OM</b><span>ITL · IPS · Orange</span></div></div>
        {PAGES.map(([k, ic, l]) => (
          <button key={k} className={"nav " + (page === k ? "on" : "")} onClick={() => go(k)}><span>{ic}</span>{l}</button>
        ))}
        {SOUS_PLATEFORME && (
          <div className="switch">
            <a className="nav" href="../fluxvision/"><span>⬢</span>Ouvrir Flux Vision</a>
            <a className="nav" href="../"><span>⌂</span>Accueil OEMI</a>
          </div>
        )}
        <small>Orange Think Tank Challenge 2026<br />Données en lecture seule depuis Neon</small>
      </aside>
      <main className="main"><Cur go={go} /></main>
    </div>
  );
}
