// Outils communs : appels API, formats français, échappement HTML, icônes, modale, toast, graphiques.

export class ErreurApi extends Error {
  constructor(statut, message) { super(message); this.statut = statut; }
}

const TECH = /relation|column|psycopg|sqlalchemy|operationalerror|connection|timeout|traceback|neon|schema|resultats|does not exist|syntax|ssl|server closed|could not|fatal|errno|keyerror|attribute|typeerror/i;
// Message compréhensible à la place d'une erreur technique (base de données, réseau, serveur).
function lisible(statut, detail) {
  const d = typeof detail === 'string' ? detail : '';
  if (d && statut < 500 && !TECH.test(d)) return d;
  if (statut === 404) return 'Aucune donnée disponible pour cette sélection.';
  return 'Le service de données est momentanément indisponible. Réessayez dans quelques instants ; si le problème persiste, contactez l’administrateur de la plateforme.';
}

export async function api(chemin, { methode = 'GET', corps } = {}) {
  const r = await fetch(chemin, {
    method: methode, credentials: 'same-origin',
    headers: corps ? { 'Content-Type': 'application/json' } : {},
    body: corps ? JSON.stringify(corps) : undefined,
  });
  if (!r.ok) {
    let msg = lisible(r.status, '');
    try {
      const j = await r.json();
      msg = Array.isArray(j.detail) ? 'Valeurs invalides : vérifiez le formulaire.' : lisible(r.status, j.detail);
    } catch { /* réponse non JSON */ }
    if (r.status === 401 && !chemin.endsWith('/api/connexion')) window.dispatchEvent(new CustomEvent('session-expiree'));
    throw new ErreurApi(r.status, msg);
  }
  const type = r.headers.get('content-type') || '';
  return type.includes('application/json') ? r.json() : r.text();
}

// ------------------------------------------------------------------ formats
const ESC = { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' };
export const esc = (v) => String(v ?? '').replace(/[&<>"']/g, (c) => ESC[c]);
const nf = new Intl.NumberFormat('fr-FR');
export const nombre = (x) => (x == null ? '—' : nf.format(Math.round(x)));
export const fcfa = (x) => (x == null ? '—' : `${nf.format(Math.round(x / 1000) * 1000)} FCFA`);
export const fcfaCourt = (x) => {
  if (x == null) return '—';
  if (Math.abs(x) >= 1e9) return `${(x / 1e9).toFixed(1).replace('.', ',')} Md`;
  if (Math.abs(x) >= 1e6) return `${(x / 1e6).toFixed(Math.abs(x) >= 1e7 ? 0 : 2).replace('.', ',')} M`;
  if (Math.abs(x) >= 1e3) return `${Math.round(x / 1e3)} k`;
  return String(Math.round(x));
};
export const pct = (p) => (p == null ? '—' : `${Math.round(p * 100)} %`);
const JOURS = ['dimanche', 'lundi', 'mardi', 'mercredi', 'jeudi', 'vendredi', 'samedi'];
const JOURS_C = ['dim.', 'lun.', 'mar.', 'mer.', 'jeu.', 'ven.', 'sam.'];
const MOIS = ['janv.', 'févr.', 'mars', 'avr.', 'mai', 'juin', 'juil.', 'août', 'sept.', 'oct.', 'nov.', 'déc.'];
export const dateObj = (iso) => { const [a, m, j] = iso.slice(0, 10).split('-').map(Number); return new Date(a, m - 1, j); };
export const jourLong = (iso) => { const d = dateObj(iso); return `${JOURS[d.getDay()]} ${d.getDate()} ${MOIS[d.getMonth()]}`; };
export const jourLongMaj = (iso) => { const t = jourLong(iso); return t.charAt(0).toUpperCase() + t.slice(1); };
export const jourCourt = (iso) => JOURS_C[dateObj(iso).getDay()];
export const dateCourte = (iso) => { const d = dateObj(iso); return `${d.getDate()} ${MOIS[d.getMonth()]}`; };
export const dateHeure = (iso) => {
  if (!iso) return '—';
  const d = new Date(iso);
  return `${d.getDate()} ${MOIS[d.getMonth()]} à ${String(d.getHours()).padStart(2, '0')}:${String(d.getMinutes()).padStart(2, '0')}`;
};
export const NIVEAUX = { eleve: 'Risque élevé', modere: 'Risque modéré', faible: 'Risque faible' };
export const NIVEAUX_ALERTE = { urgent: 'Urgent', attention: 'Attention', info: 'Info' };
export const STATUTS = { nouvelle: 'Nouvelle', planifiee: 'Planifiée', livree: 'Livrée', refusee: 'Refusée' };
export const badgeNiveau = (n) => `<span class="badge ${esc(n)}"><span class="pastille ${esc(n)}"></span>${esc(NIVEAUX[n] || n)}</span>`;
export const couleurNiveau = (n) => ({ eleve: '#cd3c14', modere: '#ffb400', faible: '#32c832' }[n] || '#8f8f8f');
export const couleurRisque = (p) => (p >= 0.6 ? '#cd3c14' : p >= 0.3 ? '#ffb400' : '#32c832');
export const quand = (iso, ref) => {
  if (!iso) return 'Aucune sur 7 jours';
  const n = Math.round((dateObj(iso) - dateObj(ref)) / 864e5);
  return n === 1 ? 'Demain' : `${jourLong(iso)} (J+${n})`;
};

// ------------------------------------------------------------------ icônes (traits simples, 24 px)
const P = {
  reseau: '<circle cx="12" cy="5" r="2"/><circle cx="5" cy="19" r="2"/><circle cx="19" cy="19" r="2"/><path d="M12 7v4M12 11l-6 6M12 11l6 6"/>',
  carte: '<path d="M9 4 3 6v14l6-2 6 2 6-2V4l-6 2-6-2z"/><path d="M9 4v14M15 6v14"/>',
  liste: '<path d="M8 6h13M8 12h13M8 18h13"/><circle cx="4" cy="6" r="1"/><circle cx="4" cy="12" r="1"/><circle cx="4" cy="18" r="1"/>',
  cloche: '<path d="M6 8a6 6 0 1 1 12 0c0 7 3 9 3 9H3s3-2 3-9"/><path d="M10 21a2 2 0 0 0 4 0"/>',
  boite: '<path d="M3 7l9-4 9 4-9 4-9-4z"/><path d="M3 7v10l9 4 9-4V7"/><path d="M12 11v10"/>',
  fleches: '<path d="M7 7h11l-3-3M17 17H6l3 3"/>',
  epi: '<path d="M12 21V9"/><path d="M12 13c-3 0-5-2-5-5 3 0 5 2 5 5zM12 13c3 0 5-2 5-5-3 0-5 2-5 5zM12 9c-2 0-3-2-3-4 2 0 3 2 3 4zM12 9c2 0 3-2 3-4-2 0-3 2-3 4z"/>',
  reglages: '<circle cx="12" cy="12" r="3"/><path d="M19.4 15a1.7 1.7 0 0 0 .3 1.8l.1.1a2 2 0 1 1-2.8 2.8l-.1-.1a1.7 1.7 0 0 0-1.8-.3 1.7 1.7 0 0 0-1 1.5V21a2 2 0 1 1-4 0v-.1a1.7 1.7 0 0 0-1.1-1.5 1.7 1.7 0 0 0-1.8.3l-.1.1a2 2 0 1 1-2.8-2.8l.1-.1a1.7 1.7 0 0 0 .3-1.8 1.7 1.7 0 0 0-1.5-1H3a2 2 0 1 1 0-4h.1a1.7 1.7 0 0 0 1.5-1.1 1.7 1.7 0 0 0-.3-1.8l-.1-.1a2 2 0 1 1 2.8-2.8l.1.1a1.7 1.7 0 0 0 1.8.3H9a1.7 1.7 0 0 0 1-1.5V3a2 2 0 1 1 4 0v.1a1.7 1.7 0 0 0 1 1.5 1.7 1.7 0 0 0 1.8-.3l.1-.1a2 2 0 1 1 2.8 2.8l-.1.1a1.7 1.7 0 0 0-.3 1.8V9a1.7 1.7 0 0 0 1.5 1H21a2 2 0 1 1 0 4h-.1a1.7 1.7 0 0 0-1.5 1z"/>',
  maison: '<path d="M3 11 12 4l9 7"/><path d="M5 10v10h14V10"/>',
  calendrier: '<rect x="3" y="5" width="18" height="16" rx="2"/><path d="M3 10h18M8 3v4M16 3v4"/>',
  envoi: '<path d="M22 2 11 13"/><path d="M22 2 15 22l-4-9-9-4 20-7z"/>',
  sortie: '<path d="M9 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h4"/><path d="M16 17l5-5-5-5M21 12H9"/>',
  telechargement: '<path d="M12 3v12M7 10l5 5 5-5"/><path d="M5 21h14"/>',
  billets: '<rect x="2" y="6" width="20" height="12" rx="2"/><circle cx="12" cy="12" r="3"/><path d="M6 10v4M18 10v4"/>',
  telephone: '<rect x="6" y="2" width="12" height="20" rx="2"/><path d="M11 18h2"/>',
  croix: '<path d="M18 6 6 18M6 6l12 12"/>',
  cible: '<circle cx="12" cy="12" r="9"/><circle cx="12" cy="12" r="5"/><circle cx="12" cy="12" r="1"/>',
  courbe: '<path d="M3 3v18h18"/><path d="M7 15l4-5 3 3 5-7"/>',
  bouclier: '<path d="M12 3 4 6v6c0 5 3.5 8 8 9 4.5-1 8-4 8-9V6l-8-3z"/><path d="M9 12l2 2 4-4"/>',
  maj: '<path d="M21 12a9 9 0 1 1-3-6.7L21 8"/><path d="M21 3v5h-5"/>',
};
export const ico = (nom, t = 20) => `<svg width="${t}" height="${t}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${P[nom] || ''}</svg>`;

// ------------------------------------------------------------------ toast et modale
let minuteur;
export function toast(msg, erreur = false) {
  const t = document.getElementById('toast');
  t.textContent = msg;
  t.className = `toast${erreur ? ' erreur' : ''}`;
  t.hidden = false;
  clearTimeout(minuteur);
  minuteur = setTimeout(() => { t.hidden = true; }, 3800);
}

export function ouvrirModale(html, { large = false } = {}) {
  const m = document.getElementById('modale');
  m.innerHTML = `<div class="boite${large ? ' large' : ''}" role="dialog" aria-modal="true">${html}</div>`;
  m.hidden = false;
  m.onclick = (e) => { if (e.target === m) fermerModale(); };
  m.querySelectorAll('[data-fermer]').forEach((b) => b.addEventListener('click', fermerModale));
  const premier = m.querySelector('input, select, textarea, button');
  if (premier) premier.focus();
  return m.querySelector('.boite');
}
export function fermerModale() {
  const m = document.getElementById('modale');
  m.hidden = true; m.innerHTML = '';
}
document.addEventListener('keydown', (e) => { if (e.key === 'Escape') fermerModale(); });

// ------------------------------------------------------------------ graphiques (Chart.js)
const graphes = new Map();
export function graphe(canvas, config) {
  if (!canvas || !window.Chart) return null;
  const ancien = graphes.get(canvas.id);
  if (ancien) ancien.destroy();
  Chart.defaults.font.family = '"Helvetica Neue", Helvetica, Arial, sans-serif';
  Chart.defaults.color = '#595959';
  const g = new Chart(canvas, config);
  graphes.set(canvas.id, g);
  return g;
}
export function detruireGraphes() { graphes.forEach((g) => g.destroy()); graphes.clear(); }
export const axeFcfa = { ticks: { callback: (v) => fcfaCourt(v) }, grid: { color: '#eee' }, border: { display: false } };
export const sansGrille = { grid: { display: false }, border: { color: '#ccc' } };

// Barre de facteurs explicatifs (effet en % sur la demande prévue)
export function effetsHtml(effets) {
  const lignes = Object.entries(effets || {}).filter(([, v]) => Math.abs(v) >= 1).sort((a, b) => Math.abs(b[1]) - Math.abs(a[1]));
  if (!lignes.length) return '<p class="muet petit">Aucun facteur marquant : journée proche de l’habitude.</p>';
  const max = Math.max(30, ...lignes.map(([, v]) => Math.abs(v)));
  return `<div class="effets">${lignes.map(([k, v]) => {
    const w = Math.min(50, (Math.abs(v) / max) * 50);
    const style = v >= 0 ? `left:50%;width:${w}%;background:var(--orange)` : `right:50%;width:${w}%;background:var(--bleu)`;
    return `<div class="effet"><span>${esc(k)}</span><div class="axe"><span style="${style}"></span></div><b class="nombre" style="text-align:right">${v > 0 ? '+' : ''}${Math.round(v)} %</b></div>`;
  }).join('')}</div><p class="muet petit" style="margin:8px 0 0">Effet de chaque famille de facteurs sur les retraits prévus, par rapport à l’habitude du point (contributions SHAP du modèle).</p>`;
}
