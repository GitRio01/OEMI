import { useEffect, useState } from "react";

const cache = new Map();

const TECH = /relation|column|psycopg|sqlalchemy|operationalerror|connection|timeout|traceback|neon|schema|resultats|does not exist|syntax|ssl|server closed|could not|fatal|errno|keyerror|attribute|typeerror|failed to fetch|networkerror|load failed/i;
/** Transforme une erreur technique (base, réseau, serveur) en message compréhensible par l'utilisateur. */
export function lisible(statut, detail) {
  const d = typeof detail === "string" ? detail : "";
  if (d && statut < 500 && !TECH.test(d)) return d;
  if (statut === 404) return "Aucune donnée disponible pour cette sélection.";
  return "Le service de données est momentanément indisponible. Réessayez dans quelques instants ; si le problème persiste, contactez l'administrateur de la plateforme.";
}


/** Récupère /api/... ; `deps` relance l'appel. Renvoie { data, error, loading }. Les réponses sont gardées en mémoire. */
export function useApi(url) {
  const [state, setState] = useState({ data: null, error: null, loading: !!url });
  useEffect(() => {
    if (!url) { setState({ data: null, error: null, loading: false }); return; }
    if (cache.has(url)) { setState({ data: cache.get(url), error: null, loading: false }); return; }
    let alive = true;
    setState((s) => ({ ...s, loading: true, error: null }));
    fetch(url.replace(/^\//, ""))   // relatif : /liquidity/api/... sous la plateforme, /api/... en autonome
      .then(async (r) => {
        if (!r.ok) { const j = await r.json().catch(() => ({})); throw new Error(lisible(r.status, j.detail)); }
        return r.json();
      })
      .then((d) => { cache.set(url, d); if (alive) setState({ data: d, error: null, loading: false }); })
      .catch((e) => alive && setState({ data: null, error: e instanceof TypeError ? lisible(0, "") : e.message, loading: false }));
    return () => { alive = false; };
  }, [url]);
  return state;
}

export const qs = (o) => new URLSearchParams(Object.entries(o).filter(([, v]) => v != null && v !== "")).toString();
export const day = (d) => (d ? String(d).slice(0, 10) : "");

export const fmt = (v, digits = 0) =>
  v == null || Number.isNaN(Number(v)) ? "—" : Number(v).toLocaleString("fr-FR", { minimumFractionDigits: digits, maximumFractionDigits: digits });
export const fcfa = (v) => {
  if (v == null) return "—";
  const a = Math.abs(v);
  if (a >= 1e9) return fmt(v / 1e9, 2) + " Md FCFA";
  if (a >= 1e6) return fmt(v / 1e6, 1) + " M FCFA";
  return fmt(v) + " FCFA";
};
export const pct = (v, d = 0) => (v == null ? "—" : (v * 100).toLocaleString("fr-FR", { minimumFractionDigits: d, maximumFractionDigits: d }) + " %");
