import React, { useEffect, useState } from "react";
import Overview from "./pages/Overview.jsx";
import Flux from "./pages/Flux.jsx";
import { Icon } from "./ui.jsx";

// Une section par fonctionnalité, comme le menu de Liquidity OM : [clé, icône, libellé, composant]
const section = (onglet) => function Section() { return <Flux onglet={onglet} />; };
const PAGES = [
  ["overview", "maison", "Vue d'ensemble", Overview],
  ["freq", "reseau", "Fréquentation", section("freq")],
  ["redr", "fleches", "Redressement multi-SIM", section("redr")],
  ["prev", "cloche", "Prévision & anomalies", section("prev")],
  ["eco", "billets", "Économie locale", section("eco")],
  ["coll", "mairie", "Collectivité", section("coll")],
  ["terr", "carte", "Territoires & villages", section("terr")],
  ["ipet", "courbe", "Potentiel territorial (IPET)", section("ipet")],
  ["implantation", "carte", "Où s'implanter ?", section("implantation")],
  ["scen", "metro", "Scénario métro", section("scen")],
  ["maxit", "telephone", "Restitution Max it", section("maxit")],
  ["valid", "courbe", "Validation des indicateurs", section("valid")],
  ["gouv", "bouclier", "Données & gouvernance", section("gouv")],
];

const LOGO = import.meta.env.BASE_URL + "orange-logo.png";
const SOUS_PLATEFORME = /^\/(liquidity|fluxvision)(\/|$)/.test(location.pathname);   // false si l'application tourne seule
const lire = () => { const h = location.hash.slice(1); return h === "flux" ? "freq" : h || "overview"; };

export default function App() {
  const [page, setPage] = useState(lire);
  useEffect(() => { const f = () => { setPage(lire()); scrollTo(0, 0); }; window.addEventListener("hashchange", f); return () => window.removeEventListener("hashchange", f); }, []);
  const go = (p) => { location.hash = p; };
  const cur = PAGES.find((p) => p[0] === page) || PAGES[0];
  const Cur = cur[3];
  return (
    <div className="layout">
      <aside className="side">
        <div className="brand"><img className="logo" src={LOGO} alt="Orange" /><div><b>Atlas</b><span>Intelligence territoriale</span></div></div>
        {PAGES.map(([k, ic, l]) => (
          <a key={k} href={"#" + k} className={"nav " + (cur[0] === k ? "on" : "")}><Icon nom={ic} />{l}</a>
        ))}
        {SOUS_PLATEFORME && (
          <div className="switch">
            <a className="nav" href="../liquidityom/"><Icon nom="reseau" />Ouvrir Liquidity OM</a>
            <a className="nav" href="../"><Icon nom="maison" />Accueil OEMI</a>
          </div>
        )}
        <small>Orange Think Tank Challenge 2026</small>
      </aside>
      <div className="cadre">
        <div className="bandeau-demo">Prototype sur données <b>simulées</b> · présences, SIM et transactions Orange Money simulées · agrégation par zone, seuil de confidentialité de 50 personnes</div>
        <div className="barre-haut">
          <h1>{cur[2]}</h1>
          <span className="espace" />
          <span className="ref">Orange Think Tank Challenge 2026</span>
        </div>
        <main className="main"><Cur go={go} /></main>
      </div>
    </div>
  );
}
