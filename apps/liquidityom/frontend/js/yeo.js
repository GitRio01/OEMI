// Écrans de la console Orange repris de l'application Liquidity et du modèle de priorité (référence) :
// priorité des points, zones sous-desservies, évaluation des modèles, IPS rural détaillé, données et limites.
// Les données sont lues par la passerelle (routes /api/admin/…).
import { api, esc, pct, nombre, fcfa, graphe, sansGrille } from './ui.js';

const cartes = [];
export function nettoyerYeo() { while (cartes.length) cartes.pop().remove(); }

const NIV = { 'élevée': '#cd3c14', 'modérée': '#ffb400', 'faible': '#32c832' };
const ZONES = { abidjan: 'Abidjan', korhogo: 'Korhogo', san_pedro: 'San-Pédro', soubre: 'Soubré' };
const zl = (z) => ZONES[z] || z;
const COUL = ['#ff7900', '#000000', '#4bb4e6', '#32c832', '#a885d8', '#ffb400'];
const liste = (s) => (s ? String(s).split(' | ').filter(Boolean) : []);
const dec = (v, d = 1) => (v == null || Number.isNaN(Number(v)) ? '—' : Number(v).toLocaleString('fr-FR', { minimumFractionDigits: d, maximumFractionDigits: d }));
const jour10 = (s) => String(s).slice(0, 10);
const sansDonnees = '';
const erreur = (el, err) => { el.innerHTML = `<div class="message-erreur">${esc(err.message)}</div>`; };

function nouvelleCarte(el, centre, zoom) {
  const c = L.map(el, { zoomControl: true }).setView(centre, zoom);
  L.tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png', { maxZoom: 18, attribution: '© OpenStreetMap' }).addTo(c);
  cartes.push(c);
  return c;
}

function ajusterCarte(c, pts) {
  if (pts.length) c.fitBounds(L.latLngBounds(pts).pad(0.12), { maxZoom: 13, animate: false });
  setTimeout(() => c.invalidateSize(), 50);
}

const kpi = (val, lib, classe = '') => `<div class="kpi ${classe}"><div class="val nombre">${val}</div><div class="lib">${esc(lib)}</div></div>`;
const barreSynth = '<p class="muet petit" style="margin:0 0 12px">Données <b>simulées</b> : transactions simulées et positions fictives des points. Les scores aident à décider et à planifier, ils ne garantissent aucun résultat.</p>';

// ================================================================== priorité des points
const P = { jour: '', h: 1, zone: '', pid: null };

export async function vuePriorite(z) {
  z.innerHTML = '<div class="vide"><span class="spinner"></span></div>';
  try {
    const d = await api('./api/admin/yeo/dates');
    if (!P.jour) P.jour = jour10(d.max);
    z.innerHTML = `${barreSynth}
      <div class="filtres" style="margin-bottom:14px">
        <label class="muet petit">Date cible <input class="select" type="date" id="y-jour" min="${jour10(d.min)}" max="${jour10(d.max)}" value="${P.jour}"></label>
        <select class="select" id="y-h" aria-label="Horizon">${(d.horizons || [1]).map((h) => `<option value="${h}" ${P.h === h ? 'selected' : ''}>J+${h}</option>`).join('')}</select>
        <select class="select" id="y-zone" aria-label="Zone"><option value="">Toutes les zones</option>${(d.zones || []).map((x) => `<option value="${x}" ${P.zone === x ? 'selected' : ''}>${esc(zl(x))}</option>`).join('')}</select>
      </div>
      <div id="y-corps"></div>`;
    const corps = z.querySelector('#y-corps');
    const rendre = () => rendrePriorite(corps);
    z.querySelector('#y-jour').onchange = (e) => { P.jour = e.target.value; P.pid = null; rendre(); };
    z.querySelector('#y-h').onchange = (e) => { P.h = Number(e.target.value); P.pid = null; rendre(); };
    z.querySelector('#y-zone').onchange = (e) => { P.zone = e.target.value; P.pid = null; rendre(); };
    rendre();
  } catch (err) { erreur(z, err); }
}

async function rendrePriorite(corps) {
  nettoyerYeo();
  corps.innerHTML = '<div class="vide"><span class="spinner"></span></div>';
  const q = new URLSearchParams({ jour: P.jour, horizon: P.h, ...(P.zone ? { zone: P.zone } : {}) });
  try {
    const pts = await api(`./api/admin/yeo/classement?${q}`);
    const cur = pts.find((p) => p.point_id === P.pid) || pts[0];
    P.pid = cur.point_id;
    const alertes = pts.filter((p) => p.alert_itl === 1 || p.alert_itl === true).length;
    corps.innerHTML = `
      <div class="grille-kpi">
        ${kpi(nombre(pts.length), 'points suivis')}
        ${kpi(nombre(alertes), 'alertes ITL (risque de rupture ≥ 10 %)', 'alerte')}
        ${kpi(nombre(pts.filter((p) => p.priority_level === 'élevée').length), 'priorité élevée (score ≥ 50)', 'attention')}
        ${kpi(pct(pts.reduce((s, p) => s + (p.p_rupture || 0), 0) / pts.length), 'risque de rupture moyen', 'orange')}
      </div>
      <div class="grille-2" style="margin-top:16px;grid-template-columns:minmax(0,1fr) minmax(0,1.15fr)">
        <section class="carte"><h2>Carte des priorités</h2><p class="muet petit">Couleur = niveau de priorité · taille = risque · positions fictives</p><div id="y-carte" style="height:430px"></div></section>
        <section class="carte"><h2>Classement</h2><p class="muet petit">ITL 60 % · IPS 20 % · exposition 20 %</p>
          <div class="table-wrap" style="max-height:430px"><table class="tab"><thead><tr><th>#</th><th>Point</th><th>Zone</th><th class="num">Risque</th><th class="num">Priorité</th><th>Niveau</th></tr></thead>
          <tbody>${pts.map((p) => `<tr class="cliquable" data-pid="${esc(p.point_id)}" ${p.point_id === P.pid ? 'style="background:#fff3e6"' : ''}><td>${p.priority_rank}</td><td><b>${esc(p.point_id)}</b></td><td>${esc(zl(p.zone))}</td>
            <td class="num">${esc(pct(p.p_rupture))}</td><td class="num">${dec(p.priority_score)}</td><td><span class="badge"><span class="pastille" style="background:${NIV[p.priority_level] || '#8f8f8f'}"></span>${esc(p.priority_level)}</span></td></tr>`).join('')}</tbody></table></div></section>
      </div>
      <div id="y-fiche" style="margin-top:16px"></div>
      <div id="y-reco" style="margin-top:16px"></div>
      <div id="y-ips" style="margin-top:16px"></div>`;
    const carte = nouvelleCarte(corps.querySelector('#y-carte'), [6.5, -5], 7);
    pts.filter((p) => p.lat != null).forEach((p) => {
      L.circleMarker([p.lat, p.lon], { radius: 4 + 8 * (p.p_rupture || 0), color: '#fff', weight: 1, fillColor: NIV[p.priority_level] || '#8f8f8f', fillOpacity: 0.9 })
        .bindTooltip(`<b>${esc(p.point_id)}</b> · ${esc(zl(p.zone))}<br>Priorité ${dec(p.priority_score)} (rang ${p.priority_rank})<br>Risque ${esc(pct(p.p_rupture))}`)
        .on('click', () => { P.pid = p.point_id; rendrePriorite(corps); }).addTo(carte);
    });
    ajusterCarte(carte, pts.filter((p) => p.lat != null).map((p) => [p.lat, p.lon]));
    corps.querySelectorAll('tr[data-pid]').forEach((tr) => { tr.onclick = () => { P.pid = tr.dataset.pid; rendrePriorite(corps); }; });
    fiche(corps.querySelector('#y-fiche'), cur);
    recommandations(corps.querySelector('#y-reco'));
    ipsZones(corps.querySelector('#y-ips'));
  } catch (err) { erreur(corps, err); }
}

async function fiche(el, p) {
  const comp = liste(String(p.composition_score || '').replace(/ · /g, ' | '));
  el.innerHTML = `<section class="carte"><h2>${esc(p.point_id)} · ${esc(zl(p.zone))} · ${esc(p.point_type)}</h2>
    <p class="muet">Priorité <b>${dec(p.priority_score)}</b> (rang ${p.priority_rank}) · risque de rupture <b>${esc(pct(p.p_rupture))}</b> le ${esc(P.jour)} · volume habituel ${esc(fcfa(p.volume_habituel_fcfa_j))} par jour · complétude ${esc(pct(p.completude))}.
    Composition : ${esc(comp.join(' · ') || '—')}.${p.donnees_manquantes ? ` Données manquantes : ${esc(p.donnees_manquantes)}.` : ''}
    ${p.observed_rupture != null ? `Rupture observée ce jour (jeu simulé) : <b>${p.observed_rupture ? 'oui' : 'non'}</b>.` : ''}</p>
    <div class="grille-2-egal"><div><h3>Ce qui fait monter ou baisser le risque</h3><div class="graphe haut"><canvas id="y-g-fac"></canvas></div></div>
      <div><h3>Évolution du risque</h3><div class="graphe haut"><canvas id="y-g-serie"></canvas></div></div></div></section>`;
  try {
    const [fac, serie] = await Promise.all([
      api(`./api/admin/yeo/facteurs?${new URLSearchParams({ point_id: p.point_id, jour: P.jour, horizon: P.h })}`),
      api(`./api/admin/yeo/point/${encodeURIComponent(p.point_id)}?horizon=${P.h}`)]);
    const f = [...fac].sort((a, b) => b.effet_points_proba - a.effet_points_proba);
    graphe(el.querySelector('#y-g-fac'), { type: 'bar',
      data: { labels: f.map((x) => `${x.libelle}${x.valeur ? ` (${x.valeur})` : ''}`), datasets: [{ data: f.map((x) => x.effet_points_proba), backgroundColor: f.map((x) => (x.effet_points_proba > 0 ? '#cd3c14' : '#32c832')) }] },
      options: { indexAxis: 'y', maintainAspectRatio: false, plugins: { legend: { display: false }, tooltip: { callbacks: { label: (c) => `${c.parsed.x > 0 ? '+' : ''}${dec(c.parsed.x)} points de probabilité` } } }, scales: { x: { grid: { color: '#eee' } }, y: { ticks: { font: { size: 11 } } } } } });
    const s = serie.serie;
    graphe(el.querySelector('#y-g-serie'), { type: 'bar', data: { labels: s.map((x) => jour10(x.date)), datasets: [
      { type: 'bar', label: 'Rupture observée (simulée)', data: s.map((x) => (x.observed_rupture ? 100 : 0)), backgroundColor: '#bbb', barThickness: 3 },
      { type: 'line', label: 'Risque prévu (%)', data: s.map((x) => Math.round(x.p_rupture * 1000) / 10), borderColor: '#ff7900', backgroundColor: 'rgba(255,121,0,.15)', fill: true, pointRadius: 0, tension: 0.2 }] },
      options: { maintainAspectRatio: false, plugins: { legend: { position: 'bottom', labels: { boxWidth: 12 } } }, scales: { y: { min: 0, max: 100, grid: { color: '#eee' } }, x: { ...sansGrille, ticks: { maxTicksLimit: 8 } } } } });
  } catch (err) { el.querySelector('.graphe').parentElement.innerHTML = `<div class="message-erreur">${esc(err.message)}</div>`; }
}

async function recommandations(el) {
  try {
    const r = await api(`./api/admin/yeo/recommandations?${new URLSearchParams({ jour: P.jour, horizon: P.h })}`);
    el.innerHTML = `<section class="carte"><h2>Transferts proposés</h2>
      <p class="muet petit">Receveur : risque de rupture ≥ 10 %. Donneur : risque ≤ 3 %, voisin, il garde au moins 2 jours de retraits. Distances à vol d'oiseau ; le processus réel de transfert reste à valider avec Orange.</p>
      <div class="table-wrap" style="max-height:340px"><table class="tab"><thead><tr><th>Point en tension</th><th class="num">Risque</th><th>Donneur</th><th class="num">Distance</th><th class="num">Montant</th><th>Pourquoi</th></tr></thead>
      <tbody>${r.map((x) => `<tr><td><b>${esc(x.recipient)}</b></td><td class="num">${esc(pct(x.recipient_p))}</td><td>${esc(x.donor || 'Réappro. externe')}</td>
        <td class="num">${x.distance_km != null ? `${dec(x.distance_km)} km` : '—'}</td><td class="num">${esc(fcfa(x.amount_fcfa))}</td><td class="petit">${esc(x.justification)}</td></tr>`).join('')
        || `<tr><td colspan="6" class="vide">Aucune recommandation pour cette date et cet horizon (calculées pour le jour courant et la période de test).</td></tr>`}</tbody></table></div></section>`;
  } catch (err) { el.innerHTML = `<section class="carte"><div class="message-erreur">${esc(err.message)}</div></section>`; }
}

async function ipsZones(el) {
  try {
    const d = await api('./api/admin/yeo/ips-zones');
    const sem = [...new Set(d.map((x) => x.semaine))].sort(), zs = [...new Set(d.map((x) => x.zone))];
    el.innerHTML = `<section class="carte"><h2>IPS des zones rurales </h2>
      <p class="muet petit">Calendrier de campagne et intensité des retraits : les trois autres critères (flux saisonniers, coopératives, accessibilité) n'ont pas encore de données, d'où une complétude de 65 %.</p>
      <div class="graphe haut"><canvas id="y-g-ips"></canvas></div></section>`;
    graphe(el.querySelector('#y-g-ips'), { type: 'line', data: { labels: sem, datasets: zs.map((zn, i) => ({ label: zl(zn), borderColor: COUL[i], backgroundColor: COUL[i], pointRadius: 0, tension: 0.2,
      data: sem.map((s) => d.find((x) => x.zone === zn && x.semaine === s)?.ips ?? null) })) },
      options: { maintainAspectRatio: false, plugins: { legend: { position: 'bottom', labels: { boxWidth: 12 } } }, scales: { y: { min: 0, max: 100, grid: { color: '#eee' } }, x: { ...sansGrille, ticks: { maxTicksLimit: 10 } } } } });
  } catch (err) { el.innerHTML = `<section class="carte"><div class="message-erreur">${esc(err.message)}</div></section>`; }
}

// ================================================================== zones sous-desservies
export async function vueZones(z) {
  const h = Number(sessionStorage.getItem('zones_h') || 1);
  z.innerHTML = '<div class="vide"><span class="spinner"></span></div>';
  try {
    const r = await api(`./api/admin/zones-sous-desservies?horizon=${h}`), zs = r.zones;
    z.innerHTML = `<section class="carte"><div class="titre-section"><h2>Zones sous-desservies</h2><span class="espace"></span>
      <select class="select" id="z-h">${[1, 2, 3, 4, 5, 6, 7].map((x) => `<option value="${x}" ${x === h ? 'selected' : ''}>J+${x}</option>`).join('')}</select></div>
      <p class="muet petit">Cellules d'environ 1,3 km où la tension (ITL moyen) et la demande par point sont les plus élevées : candidates à un nouveau point Orange Money. Situation du ${esc(r.date_reference)} (date de référence de la démonstration).</p>
      <div class="grille-2" style="margin-top:12px;grid-template-columns:minmax(0,.9fr) minmax(0,1.2fr)"><div id="z-carte" style="height:400px"></div>
      <div class="table-wrap" style="max-height:400px"><table class="tab"><thead><tr><th>Localité</th><th class="num">Points</th><th class="num">ITL moyen</th><th class="num">Demande / point</th><th class="num">Score d'ouverture</th></tr></thead>
      <tbody>${zs.map((x) => `<tr><td><b>${esc(x.commune)}</b></td><td class="num">${nombre(x.nb_points)}</td><td class="num">${dec(x.itl_moyen, 2)}</td><td class="num">${esc(fcfa(x.demande_par_point))}</td><td class="num">${nombre(x.score_ouverture)}</td></tr>`).join('')}</tbody></table></div></div></section>`;
    z.querySelector('#z-h').onchange = (e) => { sessionStorage.setItem('zones_h', e.target.value); vueZones(z); };
    const carte = nouvelleCarte(z.querySelector('#z-carte'), [5.33, -4.0], 11);
    zs.forEach((x) => L.circleMarker([x.lat, x.lon], { radius: 6 + x.score_ouverture / 8, color: '#fff', weight: 1, fillColor: '#ff7900', fillOpacity: 0.8 })
      .bindTooltip(`<b>${esc(x.commune)}</b><br>Score d'ouverture ${nombre(x.score_ouverture)}<br>ITL moyen ${dec(x.itl_moyen, 2)}`).addTo(carte));
    ajusterCarte(carte, zs.map((x) => [x.lat, x.lon]));
  } catch (err) { erreur(z, err); }
}

// ================================================================== modèles et évaluation
export async function vueModeles(z) {
  z.innerHTML = `<div id="m-yeo"><div class="vide"><span class="spinner"></span></div></div><div id="m-embarque" style="margin-top:16px"></div>`;
  modeleYeo(z.querySelector('#m-yeo'));
  modeleEmbarque(z.querySelector('#m-embarque'));
}

async function modeleYeo(el) {
  try {
    const m = await api('./api/admin/yeo/modele');
    const j = (k) => { try { return JSON.parse(m[k] || '{}'); } catch { return {}; } };
    const pr = j('priority_meta'), ips = j('ips_meta'), rc = j('reco_meta');
    const poids = pr.weights ? Object.entries(pr.weights).map(([k, v]) => `${k} ${Math.round(v * 100)} %`).join(' · ') : '';
    el.innerHTML = `<section class="carte"><h2>Modèle de priorité (référence)</h2>${barreSynth}
      <div class="grille-kpi">${kpi(esc(pr.version || '—'), `score de priorité — ${poids}`)}${kpi(esc(ips.version || '—'), `IPS — ${(ips.available_criteria || []).length} critères sur 5 disponibles`)}
        ${kpi(esc(rc.version || '—'), rc.backtest ? `recommandations — ${Math.round(rc.backtest['précision des receveurs'] * 100)} % de receveurs corrects` : 'recommandations')}</div>
      <details style="margin-top:12px"><summary><b>Fiche de scoring</b> (formule, poids, backtest, limites)</summary><pre style="white-space:pre-wrap;font-size:12.5px">${esc(m.fiche_scoring_y5 || '')}</pre></details>
      <details style="margin-top:8px"><summary><b>Fiche de recommandations</b> (règles, sensibilité, limites)</summary><pre style="white-space:pre-wrap;font-size:12.5px">${esc(m.fiche_reco_y6 || '')}</pre></details></section>`;
  } catch (err) { erreur(el, err); }
}

async function modeleEmbarque(el) {
  try {
    const m = await api('./api/admin/metrics');
    const u = Object.entries(m.urbain_par_horizon || {}), fi = Object.entries(m.importance_familles || {}).map(([k, v]) => [k, v * 100]).sort((a, b) => a[1] - b[1]), r = m.rural || {};
    el.innerHTML = `<section class="carte"><h2>Modèle embarqué dans cette application (XGBoost) — évaluation</h2>
      <p class="muet petit">Période de test : juillet → octobre 2026, validation chronologique stricte. WAPE = Σ|erreur| / Σ réel. AUC : capacité de l'ITL à distinguer les jours de rupture. Capture @20 % : part des ruptures évitables en réapprovisionnant chaque jour les 20 % de points au score le plus élevé.</p>
      <div class="table-wrap"><table class="tab"><thead><tr><th>Horizon</th><th class="num">WAPE modèle</th><th class="num">WAPE naïf J-7</th><th class="num">AUC ITL</th><th class="num">AUC naïf</th><th class="num">Brier ITL</th><th class="num">Capture @20 %</th><th class="num">Capture naïf</th></tr></thead>
      <tbody>${u.map(([h, x]) => `<tr><td><b>J+${esc(h)}</b></td><td class="num">${dec(x.modele?.WAPE, 3)}</td><td class="num">${dec(x['naif_J-7']?.WAPE, 3)}</td><td class="num">${dec(x.AUC_ITL, 3)}</td><td class="num">${dec(x.AUC_naif, 3)}</td><td class="num">${dec(x.Brier_ITL, 3)}</td><td class="num">${dec(x.capture20_ITL, 3)}</td><td class="num">${dec(x.capture20_naif, 3)}</td></tr>`).join('')}</tbody></table></div>
      <div class="grille-2-egal" style="margin-top:14px"><div><h3>Importance des familles de facteurs</h3><div class="graphe haut"><canvas id="m-g-imp"></canvas></div></div>
        <div><h3>Mode rural — besoin hebdomadaire à S+4</h3><div class="table-wrap"><table class="tab"><thead><tr><th>Modèle</th><th class="num">MAE</th><th class="num">WAPE</th></tr></thead><tbody>
          ${[['OEMI (XGBoost + IPS)', r.modele], ['Naïf même semaine N-1', r['naif_S-52']], ['Naïf dernière observation', r.naif_dernier_obs]].map(([n, x]) => `<tr><td>${esc(n)}</td><td class="num">${nombre(x?.MAE)}</td><td class="num">${dec(x?.WAPE, 3)}</td></tr>`).join('')}</tbody></table></div>
          <p class="muet petit">Couverture de l'intervalle à 80 % : ${esc(pct(r.couverture_IC80))} · corrélation IPS / besoin : ${dec(r.corr_IPS_besoin, 2)}.</p></div></div></section>`;
    graphe(el.querySelector('#m-g-imp'), { type: 'bar', data: { labels: fi.map((x) => x[0]), datasets: [{ data: fi.map((x) => x[1]), backgroundColor: '#ff7900' }] },
      options: { indexAxis: 'y', maintainAspectRatio: false, plugins: { legend: { display: false }, tooltip: { callbacks: { label: (c) => `${dec(c.parsed.x)} %` } } }, scales: { x: { grid: { color: '#eee' } } } } });
  } catch (err) { erreur(el, err); }
}

// ================================================================== données et limites
export function vueDonnees(z) {
  const lignes = [['Orange Money (simulé)', 'Cash-in, cash-out, fonds de caisse, ruptures par point (simulateur)', 'Synthétique'],
    ['Mobilité Flux Vision (simulée)', 'Présence agrégée par hexagone et par jour, seuil de 50 personnes', 'Synthétique'],
    ['Calendriers', 'Jours fériés, jours de paie, jours de marché', 'Public / hypothèses'],
    ['Conseil Café-Cacao / CCA', 'Calendrier des campagnes cacao et anacarde', 'Public (forme simplifiée)'],
    ['RGPH 2021, OpenStreetMap, WorldPop', 'Population, villes et villages, commerces, grille de population', 'Réel · public / ODbL']];
  z.innerHTML = `<div class="grille-2-egal"><section class="carte"><h2>Sources</h2><div class="table-wrap"><table class="tab"><thead><tr><th>Source</th><th>Contenu</th><th>Statut</th></tr></thead>
    <tbody>${lignes.map(([s, c, t]) => `<tr><td><b>${esc(s)}</b></td><td>${esc(c)}</td><td>${esc(t)}</td></tr>`).join('')}</tbody></table></div></section>
    <section class="carte"><h2>Règles et limites</h2><ul style="line-height:1.7;padding-left:18px">
      <li>Les scores sont des <b>aides à la décision, jamais des garanties</b> : chaque fiche affiche les facteurs, la complétude et l'incertitude.</li>
      <li>Validation <b>chronologique</b> stricte : les modèles ne voient jamais la période de test.</li>
      <li>Les positions des points du modèle de priorité sont <b>fictives</b> ; tant que les points OSM ne sont pas branchés, distances et cellules sont indicatives.</li>
      <li>Les flux de population et les revenus agricoles utilisés en prévision sont eux-mêmes des <b>prévisions</b>.</li>
      <li>Hors périmètre : données individuelles, trajectoires, prédiction garantie de chiffre d'affaires, déploiement industriel.</li>
      <li>Conformité : agrégation au niveau point ou zone ; hébergement local et autorisation de l'ARTCI requis avant tout passage sur données réelles (loi n° 2013-450).</li></ul></section></div>`;
}

// ================================================================== IPS rural détaillé (ajouté sous « Zones agricoles »)
const IPS_LIB = { calendrier: 'Calendrier de campagne', flux_saisonniers: 'Flux saisonniers', revenus_attendus: 'Revenus agricoles', cooperatives: 'Coopératives', accessibilite: 'Accessibilité' };
const IPS_DEFAUT = { calendrier: 0.35, flux_saisonniers: 0.2, revenus_attendus: 0.25, cooperatives: 0.1, accessibilite: 0.1 };
const R = { w: { ...IPS_DEFAUT }, wi: null, loc: 'Soubré', dep: '', sp: '' };

export async function sectionRuralDetail(el) {
  el.innerHTML = '<section class="carte"><div class="vide"><span class="spinner"></span></div></section>';
  try {
    const [tout, att] = await Promise.all([api('./api/admin/rural-detail/tout'), api('./api/admin/rural-detail/rattachement').catch(() => [])]);
    const spDe = Object.fromEntries(att.map((a) => [a.localite, a]));
    const semaines = [...new Set(tout.map((r) => jour10(r.semaine)))].sort();
    if (R.wi == null) R.wi = Math.max(0, semaines.length - 10);
    const deps = [...new Set(att.map((a) => a.departement).filter(Boolean))].sort();
    const rendre = () => dessinerRural(el, tout, semaines, spDe, deps);
    rendre();
  } catch (err) { el.innerHTML = `<section class="carte"><h2>Analyse détaillée de l'IPS</h2><div class="message-erreur">${esc(err.message)}</div>${sansDonnees}</section>`; }
}

function dessinerRural(el, tout, semaines, spDe, deps) {
  nettoyerYeo();
  const tot = Object.values(R.w).reduce((a, b) => a + b, 0) || 1;
  const sps = [...new Set(Object.values(spDe).filter((a) => a.sous_prefecture && (!R.dep || a.departement === R.dep)).map((a) => a.sous_prefecture))].sort();
  const rr = tout.filter((r) => (!R.dep || spDe[r.localite]?.departement === R.dep) && (!R.sp || spDe[r.localite]?.sous_prefecture === R.sp)).map((r) => {
    const ips = Object.keys(R.w).reduce((a, k) => a + (100 * R.w[k] / tot) * (r[`n_${k}`] ?? 0), 0);
    return { ...r, semaine: jour10(r.semaine), sp: spDe[r.localite]?.sous_prefecture || '—', ips, priorite: 0.85 * ips + 0.15 * 100 * (r.completude ?? 0) };
  });
  const wk = semaines[R.wi ?? 0];
  const cur = rr.filter((r) => r.semaine === wk).sort((a, b) => b.priorite - a.priorite);
  const locs = [...new Set(rr.map((r) => r.localite))].sort();
  if (!locs.includes(R.loc)) R.loc = cur[0]?.localite || locs[0];
  const hist = rr.filter((r) => r.localite === R.loc);
  const row = cur.find((r) => r.localite === R.loc);
  const parts = row ? Object.keys(R.w).map((k) => [IPS_LIB[k], (100 * R.w[k] / tot) * (row[`n_${k}`] ?? 0)]).sort((a, b) => b[1] - a[1]) : [];
  el.innerHTML = `<section class="carte"><h2>Analyse détaillée de l'IPS </h2>
    <p class="muet petit">Modifiez les pondérations : le classement se recalcule aussitôt (poids ramenés à 100 %). Le rattachement à la sous-préfecture vient du RGPH 2021 et d'OpenStreetMap.</p>
    <div class="filtres" style="margin:10px 0">${Object.keys(R.w).map((k) => `<label class="muet petit" style="min-width:190px">${esc(IPS_LIB[k])} : <b>${Math.round(100 * R.w[k] / tot)} %</b>
      <input type="range" data-w="${k}" min="0" max="1" step="0.05" value="${R.w[k]}" style="width:100%;accent-color:var(--orange)"></label>`).join('')}
      <button class="btn contour petit" id="r-reset">Réinitialiser</button></div>
    <div class="filtres" style="margin-bottom:10px">
      <select class="select" id="r-dep"><option value="">Tous les départements</option>${deps.map((d) => `<option ${R.dep === d ? 'selected' : ''}>${esc(d)}</option>`).join('')}</select>
      <select class="select" id="r-sp"><option value="">Toutes les sous-préfectures</option>${sps.map((s) => `<option ${R.sp === s ? 'selected' : ''}>${esc(s)}</option>`).join('')}</select>
      <label class="muet petit" style="min-width:300px">Semaine du <b>${esc(wk || '')}</b><input type="range" id="r-sem" min="0" max="${semaines.length - 1}" value="${R.wi ?? 0}" style="width:100%;accent-color:var(--orange)"></label></div>
    ${cur.length ? '' : '<div class="vide">Aucune localité scorée dans cette sélection.</div>'}
    <div class="grille-2" style="grid-template-columns:minmax(0,.8fr) minmax(0,1.3fr)"><div id="r-carte" style="height:380px"></div>
      <div class="table-wrap" style="max-height:380px"><table class="tab"><thead><tr><th>Localité</th><th>Sous-préf.</th><th class="num">IPS</th><th class="num">Besoin S+4</th><th class="num">Bas (P10)</th><th class="num">Haut (P90)</th><th class="num">Complétude</th><th class="num">Priorité</th></tr></thead>
      <tbody>${cur.map((r) => `<tr class="cliquable" data-loc="${esc(r.localite)}" ${r.localite === R.loc ? 'style="background:#fff3e6"' : ''}><td><b>${esc(r.localite)}</b></td><td>${esc(r.sp)}</td><td class="num">${nombre(r.ips)}</td>
        <td class="num">${nombre(r.prev_besoin)}</td><td class="num">${nombre(r.prev_bas)}</td><td class="num">${nombre(r.prev_haut)}</td><td class="num">${r.completude == null ? '—' : esc(pct(r.completude))}</td><td class="num">${nombre(r.priorite)}</td></tr>`).join('')}</tbody></table></div></div>
    <div class="titre-section" style="margin-top:14px"><h3>Besoin de liquidité des points OM — ${esc(R.loc)}</h3><span class="espace"></span>
      <select class="select" id="r-loc">${locs.map((l) => `<option ${l === R.loc ? 'selected' : ''}>${esc(l)}</option>`).join('')}</select></div>
    <p class="muet petit">Prévision à 4 semaines avec intervalle à 80 %. ${row ? `Décomposition de l'IPS cette semaine : ${parts.map(([k, v]) => `${esc(k)} ${nombre(v)} pts`).join(' · ')}.` : ''}</p>
    <div class="graphe haut"><canvas id="r-g"></canvas></div></section>`;
  el.querySelectorAll('input[data-w]').forEach((i) => { i.onchange = () => { R.w[i.dataset.w] = Number(i.value); dessinerRural(el, tout, semaines, spDe, deps); }; });
  el.querySelector('#r-reset').onclick = () => { R.w = { ...IPS_DEFAUT }; dessinerRural(el, tout, semaines, spDe, deps); };
  el.querySelector('#r-dep').onchange = (e) => { R.dep = e.target.value; R.sp = ''; dessinerRural(el, tout, semaines, spDe, deps); };
  el.querySelector('#r-sp').onchange = (e) => { R.sp = e.target.value; dessinerRural(el, tout, semaines, spDe, deps); };
  el.querySelector('#r-sem').onchange = (e) => { R.wi = Number(e.target.value); dessinerRural(el, tout, semaines, spDe, deps); };
  el.querySelector('#r-loc').onchange = (e) => { R.loc = e.target.value; dessinerRural(el, tout, semaines, spDe, deps); };
  el.querySelectorAll('tr[data-loc]').forEach((tr) => { tr.onclick = () => { R.loc = tr.dataset.loc; dessinerRural(el, tout, semaines, spDe, deps); }; });
  const carte = nouvelleCarte(el.querySelector('#r-carte'), [7.1, -6.3], 6), maxB = Math.max(1, ...cur.map((x) => x.prev_besoin || 0));
  cur.filter((d) => d.lat != null).forEach((d) => L.circleMarker([d.lat, d.lon], { radius: 5 + 14 * Math.sqrt((d.prev_besoin || 0) / maxB), color: '#b34700', weight: 1, fillColor: `rgba(255,121,0,${0.25 + 0.7 * d.ips / 100})`, fillOpacity: 1 })
    .bindTooltip(`<b>${esc(d.localite)}</b> (${esc(d.filiere)})<br>IPS ${nombre(d.ips)}<br>Besoin S+4 : ${esc(fcfa(d.prev_besoin))}`).on('click', () => { R.loc = d.localite; dessinerRural(el, tout, semaines, spDe, deps); }).addTo(carte));
  ajusterCarte(carte, cur.filter((d) => d.lat != null).map((d) => [d.lat, d.lon]));
  graphe(el.querySelector('#r-g'), { type: 'line', data: { labels: hist.map((x) => x.semaine), datasets: [
    { label: 'Bas (P10)', data: hist.map((x) => x.prev_bas / 1e6), borderWidth: 0, pointRadius: 0, backgroundColor: 'rgba(255,121,0,.18)' },
    { label: 'Intervalle 80 %', data: hist.map((x) => x.prev_haut / 1e6), borderWidth: 0, pointRadius: 0, backgroundColor: 'rgba(255,121,0,.18)', fill: '-1' },
    { label: 'Besoin observé (simulé)', data: hist.map((x) => x.besoin_liquidite_fcfa / 1e6), borderColor: '#000', backgroundColor: '#000', pointRadius: 0, borderWidth: 2 },
    { label: 'Prévision S+4', data: hist.map((x) => x.prev_besoin / 1e6), borderColor: '#ff7900', backgroundColor: '#ff7900', pointRadius: 0, borderWidth: 2 }] },
    options: { maintainAspectRatio: false, plugins: { legend: { position: 'bottom', labels: { boxWidth: 12, filter: (i) => i.text !== 'Bas (P10)' } } }, scales: { y: { grid: { color: '#eee' }, title: { display: true, text: 'millions de FCFA' } }, x: { ...sansGrille, ticks: { maxTicksLimit: 10 } } } } });
}
