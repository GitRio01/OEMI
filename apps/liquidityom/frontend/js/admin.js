// Espace Orange (administrateur et superviseurs) : vue large du réseau Orange Money.
import {
  api, esc, ico, jourLongMaj, fcfa, fcfaCourt, pct, nombre, jourLong, jourCourt, dateCourte, dateHeure, dateObj, badgeNiveau, NIVEAUX,
  NIVEAUX_ALERTE, STATUTS, quand, toast, ouvrirModale, fermerModale, graphe, detruireGraphes, axeFcfa, sansGrille,
  effetsHtml, couleurNiveau, couleurRisque,
} from './ui.js';
import { deconnexion } from './app.js';
import { vuePriorite, vueZones, vueModeles, vueDonnees, sectionRuralDetail, nettoyerYeo } from './yeo.js';

let racine, etat, reseau = null, carte = null;
const filtres = { commune: '', type: '', niveau: '', recherche: '' };
const tri = { cle: 'jours_avant_rupture', sens: 1 };
const selection = new Set();
const VUES = [
  ['reseau', 'Vue réseau', 'reseau'], ['localites', 'Localités', 'carte'], ['points', 'Points à risque', 'liste'],
  ['alertes', 'Alertes', 'cloche'], ['demandes', 'Demandes', 'boite'], ['reequilibrage', 'Rééquilibrage', 'fleches'],
  ['rural', 'Zones agricoles', 'epi'], ['priorite', 'Priorité IA', 'cible'], ['zones', 'Zones sous-desservies', 'carte'],
  ['modeles', 'Modèles & évaluation', 'courbe'], ['donnees', 'Données & limites', 'bouclier'],
  ['territoires', 'Territoires & villages', 'carte'], ['parametres', 'Paramètres', 'reglages'],
];
const TYPES = ['Marché', 'Gare routière', 'Bureaux', 'Résidentiel'];

export function demarrerAdmin(el, e) {
  racine = el; etat = e;
  window.onhashchange = route;
  if (!location.hash.startsWith('#/')) location.hash = '#/reseau';
  route();
}

function vueCourante() {
  const m = location.hash.match(/^#\/([\w-]+)(?:\/(.+))?/) || [];
  return { vue: m[1] || 'reseau', arg: m[2] ? decodeURIComponent(m[2]) : null };
}

async function route() {
  const { vue, arg } = vueCourante();
  if (vue === 'point' && arg) { if (!reseau) await chargerReseau(false); cadre('points'); vuePoints(); return ouvrirFiche(arg); }
  cadre(vue);
  const z = racine.querySelector('#contenu');
  z.innerHTML = '<div class="vide"><span class="spinner"></span><p>Exécution du modèle…</p></div>';
  try {
    if (['reseau', 'localites', 'points'].includes(vue) && !reseau) await chargerReseau(false);
    ({ reseau: vueReseau, localites: vueLocalites, points: vuePoints, alertes: vueAlertes, demandes: vueDemandes,
      reequilibrage: vueReequilibrage, rural: vueRural, priorite: () => vuePriorite(z), zones: () => vueZones(z),
      modeles: () => vueModeles(z), donnees: () => vueDonnees(z), territoires: vueTerritoires, parametres: vueParametres }[vue] || vueReseau)();
  } catch (err) {
    z.innerHTML = `<div class="vide">${esc(err.message)}</div>`;
  }
}

async function chargerReseau(rafraichir = true) {
  reseau = await api('./api/admin/reseau');
  if (rafraichir) route();
}

function cadre(vue) {
  detruireGraphes();
  nettoyerYeo();
  if (carte) { carte.remove(); carte = null; }
  const u = etat.utilisateur, nouv = reseau ? reseau.kpi.demandes_nouvelles : 0;
  const ref = reseau ? reseau.date_reference : etat.parametres.date_reference;
  racine.innerHTML = `
  <div class="admin">
    <aside>
      <div class="marque"><img class="logo" src="./static/img/orange-logo.png" alt="Orange"><div><b>Liquidity OM</b><small>Console réseau</small></div></div>
      ${VUES.filter(([k]) => k !== 'parametres' || u.role === 'admin' || true).map(([k, l, i]) => `
        <a href="#/${k}" class="${vue === k ? 'actif' : ''}">${ico(i, 19)}${esc(l)}${k === 'demandes' && nouv ? `<span class="compte">${nouv}</span>` : ''}</a>`).join('')}
      <div class="pied">${esc(u.nom)}<br>${u.communes ? `Périmètre : ${esc(u.communes.join(', '))}` : 'Périmètre : tout le réseau'}
        <br><br><button class="btn contour petit" id="b-sortie" style="color:#fff;border-color:#555">${ico('sortie', 15)} Déconnexion</button></div>
    </aside>
    <main>
      <div class="bandeau-demo">Prototype sur données <b>simulées</b> · prévisions du modèle XGBoost entraîné sur l’historique jusqu’au 30 juin 2026</div>
      <div class="barre-haut">
        <h1>${esc((VUES.find(([k]) => k === vue) || VUES[0])[1])}</h1>
        <span class="ref">Aujourd’hui (démo) : <b>${esc(jourLongMaj(ref))} 2026</b> · seuil d’alerte ${esc(pct(etat.parametres.seuil_alerte))}</span>
        <span class="espace"></span>
        <button class="btn contour petit" id="b-alerte-haut">${ico('envoi', 16)} Alerter des points</button>
      </div>
      <div class="contenu" id="contenu"></div>
    </main>
  </div>`;
  racine.querySelector('#b-sortie').onclick = deconnexion;
  racine.querySelector('#b-alerte-haut').onclick = () => { location.hash = '#/alertes'; };
}

// ------------------------------------------------------------------ filtres communs
function pointsFiltres() {
  const q = filtres.recherche.trim().toLowerCase();
  return reseau.points.filter((p) => (!filtres.commune || p.commune === filtres.commune) && (!filtres.type || p.type === filtres.type)
    && (!filtres.niveau || p.niveau === filtres.niveau) && (!q || p.point_id.toLowerCase().includes(q) || p.commune.toLowerCase().includes(q)));
}

function barreFiltres(avecRecherche = false) {
  const communes = [...new Set(reseau.points.map((p) => p.commune))].sort();
  return `<div class="filtres">
    ${avecRecherche ? `<input class="select" id="f-q" type="search" placeholder="Rechercher un point…" value="${esc(filtres.recherche)}" style="min-width:200px">` : ''}
    <select class="select" id="f-commune" aria-label="Commune"><option value="">Toutes les localités</option>${communes.map((c) => `<option ${filtres.commune === c ? 'selected' : ''}>${esc(c)}</option>`).join('')}</select>
    <select class="select" id="f-type" aria-label="Type de point"><option value="">Tous les types</option>${TYPES.map((t) => `<option ${filtres.type === t ? 'selected' : ''}>${esc(t)}</option>`).join('')}</select>
    <select class="select" id="f-niveau" aria-label="Niveau de risque"><option value="">Tous les niveaux</option>${Object.entries(NIVEAUX).map(([k, l]) => `<option value="${k}" ${filtres.niveau === k ? 'selected' : ''}>${esc(l)}</option>`).join('')}</select>
  </div>`;
}

function brancherFiltres(z, rendu) {
  [['#f-commune', 'commune'], ['#f-type', 'type'], ['#f-niveau', 'niveau']].forEach(([s, k]) => {
    const el = z.querySelector(s); if (el) el.onchange = () => { filtres[k] = el.value; rendu(); };
  });
  const q = z.querySelector('#f-q');
  if (q) q.oninput = () => { filtres.recherche = q.value; rendu(true); };
}

function kpis(pts) {
  const k = {
    points: pts.length, eleve: pts.filter((p) => p.niveau === 'eleve').length,
    demain: pts.filter((p) => p.jours_avant_rupture === 1).length, semaine: pts.filter((p) => p.date_rupture).length,
    montant: pts.reduce((s, p) => s + (p.montant_a_prevoir || 0), 0), uv: pts.filter((p) => p.date_manque_uv).length,
  };
  return `<div class="grille-kpi">
    <div class="kpi"><div class="val nombre">${nombre(k.points)}</div><div class="lib">points Orange Money suivis</div></div>
    <div class="kpi alerte"><div class="val nombre">${nombre(k.demain)}</div><div class="lib">ruptures de cash prévues demain</div></div>
    <div class="kpi attention"><div class="val nombre">${nombre(k.semaine)}</div><div class="lib">points avec une rupture prévue sous 7 jours</div></div>
    <div class="kpi alerte"><div class="val nombre">${nombre(k.eleve)}</div><div class="lib">points en risque élevé</div></div>
    <div class="kpi orange"><div class="val nombre">${esc(fcfaCourt(k.montant))}</div><div class="lib">FCFA de complément à prévoir</div></div>
    <div class="kpi"><div class="val nombre">${nombre(k.uv)}</div><div class="lib">points à court d’UV sous 7 jours</div></div>
  </div>`;
}

// ================================================================== vue réseau
function vueReseau() {
  const z = racine.querySelector('#contenu');
  const rendu = () => {
    const pts = pointsFiltres();
    z.innerHTML = `
      <div class="titre-section">${barreFiltres()}<span class="espace"></span>
        <a class="btn contour petit" href="./api/admin/export.csv">${ico('telechargement', 16)} Exporter (CSV)</a></div>
      ${kpis(pts)}
      <div class="grille-2">
        <section class="carte">
          <div class="titre-section"><h2>Carte des points</h2><span class="espace"></span>
            <div class="legende"><span><span class="pastille eleve"></span>élevé</span><span><span class="pastille modere"></span>modéré</span><span><span class="pastille faible"></span>faible</span><span>taille = retraits prévus</span></div></div>
          <div id="carte-reseau"></div>
        </section>
        <section class="carte">
          <div class="titre-section"><h2>À surveiller en priorité</h2><span class="espace"></span><a href="#/points" class="petit">Tout voir</a></div>
          <div class="liste-surveillance">${pts.filter((p) => p.date_rupture).slice(0, 25).map(itemPoint).join('') || '<div class="vide">Aucune rupture prévue.</div>'}</div>
        </section>
      </div>
      <div class="grille-2-egal">
        <section class="carte"><h2>Points à risque par jour</h2><div class="graphe"><canvas id="g-jours"></canvas></div>
          <p class="petit muet" style="margin:8px 0 0">Nombre de points dont le risque de rupture dépasse le seuil, jour par jour (prévision du modèle).</p></section>
        <section class="carte"><div class="titre-section"><h2>Par localité</h2><span class="espace"></span><a href="#/localites" class="petit">Détail</a></div>
          <div class="graphe"><canvas id="g-loc"></canvas></div></section>
      </div>`;
    brancherFiltres(z, rendu);
    z.querySelectorAll('[data-point]').forEach((el) => el.addEventListener('click', () => ouvrirFiche(el.dataset.point)));
    dessinerCarte(pts);
    const pj = joursRisque(pts);
    graphe(z.querySelector('#g-jours'), {
      type: 'bar',
      data: { labels: pj.map((d) => `${jourCourt(d.date)} ${dateObj(d.date).getDate()}`),
        datasets: [{ label: 'Points à risque', data: pj.map((d) => d.n), backgroundColor: pj.map((d) => (d.n > pts.length * 0.15 ? '#cd3c14' : '#ff7900')), borderRadius: 5 }] },
      options: { maintainAspectRatio: false, plugins: { legend: { display: false } }, scales: { y: { beginAtZero: true, grid: { color: '#eee' }, border: { display: false } }, x: sansGrille } },
    });
    const loc = parLocalite(pts);
    graphe(z.querySelector('#g-loc'), {
      type: 'bar',
      data: { labels: loc.map((l) => l.commune),
        datasets: [{ label: 'Risque élevé', data: loc.map((l) => l.eleve), backgroundColor: '#cd3c14', borderRadius: 3 },
          { label: 'Modéré', data: loc.map((l) => l.modere), backgroundColor: '#ffb400', borderRadius: 3 },
          { label: 'Faible', data: loc.map((l) => l.points - l.eleve - l.modere), backgroundColor: '#d9d9d9', borderRadius: 3 }] },
      options: { indexAxis: 'y', maintainAspectRatio: false, plugins: { legend: { position: 'bottom', labels: { boxWidth: 12 } } },
        scales: { x: { stacked: true, grid: { color: '#eee' }, border: { display: false } }, y: { stacked: true, grid: { display: false }, ticks: { autoSkip: false } } },
        onClick: (_e, el) => { if (el.length) { filtres.commune = loc[el[0].index].commune; rendu(); } } },
    });
  };
  rendu();
}

function itemPoint(p) {
  return `<div class="item-point" data-point="${esc(p.point_id)}" role="button" tabindex="0">
    <span class="pastille ${esc(p.niveau)}"></span>
    <div><b>${esc(p.point_id)}</b> <span class="muet petit">${esc(p.commune)} · ${esc(p.type)}</span>
      <div class="petit">Rupture : <b>${esc(quand(p.date_rupture, reseau.date_reference))}</b>${p.raisons_rupture?.length ? ` · ${esc(p.raisons_rupture.join(', '))}` : ''}</div></div>
    <div style="text-align:right"><b class="nombre">${esc(pct(p.risque_max))}</b><div class="petit muet">+${esc(fcfaCourt(p.montant_a_prevoir))}</div></div>
  </div>`;
}

function joursRisque(pts) {
  const s = etat.parametres.seuil_alerte;
  return reseau.par_jour.map((d, h) => ({ date: d.date, n: pts.filter((p) => (p.risques[h] || 0) >= s).length }));
}

function parLocalite(pts) {
  const m = new Map();
  pts.forEach((p) => {
    const l = m.get(p.commune) || { commune: p.commune, points: 0, eleve: 0, modere: 0, demain: 0, semaine: 0, montant: 0, retraits: 0, risque: 0, uv: 0, demandes: 0, lat: 0, lon: 0 };
    l.points += 1; l.eleve += p.niveau === 'eleve'; l.modere += p.niveau === 'modere'; l.demain += p.jours_avant_rupture === 1;
    l.semaine += !!p.date_rupture; l.montant += p.montant_a_prevoir || 0; l.retraits += p.retraits_prevus_7j; l.risque += p.risque_max;
    l.uv += !!p.date_manque_uv; l.demandes += p.demandes_ouvertes; l.lat += p.lat; l.lon += p.lon;
    m.set(p.commune, l);
  });
  return [...m.values()].map((l) => ({ ...l, risque: l.risque / l.points, lat: l.lat / l.points, lon: l.lon / l.points }))
    .sort((a, b) => b.eleve - a.eleve || b.risque - a.risque);
}

function dessinerCarte(pts) {
  const el = racine.querySelector('#carte-reseau');
  if (!el || !window.L) return;
  carte = L.map(el, { zoomControl: true, attributionControl: true }).setView([5.33, -4.0], 12);
  L.tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png', {
    maxZoom: 18, attribution: '© OpenStreetMap',
  }).addTo(carte);
  const maxR = Math.max(...pts.map((p) => p.retraits_prevus_demain), 1);
  const ordre = { faible: 0, modere: 1, eleve: 2 };
  [...pts].sort((a, b) => ordre[a.niveau] - ordre[b.niveau]).forEach((p) => {
    const m = L.circleMarker([p.lat, p.lon], {
      radius: 4 + 9 * Math.sqrt(p.retraits_prevus_demain / maxR), color: '#fff', weight: 1, fillColor: couleurNiveau(p.niveau), fillOpacity: 0.9,
    }).addTo(carte);
    m.bindTooltip(`<b>${esc(p.point_id)}</b> · ${esc(p.commune)}<br>${esc(NIVEAUX[p.niveau])} (${esc(pct(p.risque_max))})<br>Rupture : ${esc(quand(p.date_rupture, reseau.date_reference))}`);
    m.on('click', () => ouvrirFiche(p.point_id));
  });
  if (pts.length) carte.fitBounds(L.latLngBounds(pts.map((p) => [p.lat, p.lon])).pad(0.08));
}

// ================================================================== localités
function vueLocalites() {
  const z = racine.querySelector('#contenu');
  const loc = parLocalite(reseau.points);
  z.innerHTML = `
    <section class="carte">
      <div class="titre-section"><h2>Situation par localité</h2><span class="espace"></span><span class="muet petit">Cliquer une ligne pour voir ses points</span></div>
      <div class="table-wrap"><table class="tab">
        <thead><tr><th>Localité</th><th class="num">Points</th><th class="num">Risque élevé</th><th class="num">Modéré</th><th class="num">Ruptures demain</th>
          <th class="num">Ruptures sous 7 j</th><th>Risque moyen</th><th class="num">Complément à prévoir</th><th class="num">Retraits prévus (7 j)</th><th class="num">Manque d’UV</th><th class="num">Demandes</th></tr></thead>
        <tbody>${loc.map((l) => `<tr class="cliquable" data-commune="${esc(l.commune)}">
          <td><b>${esc(l.commune)}</b></td><td class="num">${l.points}</td><td class="num">${l.eleve ? `<b style="color:var(--rouge)">${l.eleve}</b>` : 0}</td>
          <td class="num">${l.modere}</td><td class="num">${l.demain}</td><td class="num">${l.semaine}</td>
          <td><div class="ligne-flex"><div class="barre" style="width:90px"><span style="width:${Math.round(l.risque * 100)}%;background:${couleurRisque(l.risque)}"></span></div><span class="nombre petit">${esc(pct(l.risque))}</span></div></td>
          <td class="num">${esc(fcfa(l.montant))}</td><td class="num">${esc(fcfaCourt(l.retraits))}</td><td class="num">${l.uv}</td><td class="num">${l.demandes}</td></tr>`).join('')}</tbody>
      </table></div>
    </section>
    <div class="grille-2-egal">
      <section class="carte"><h2>Complément de cash à prévoir par localité</h2><div class="graphe haut"><canvas id="g-montant"></canvas></div></section>
      <section class="carte"><h2>Répartition des niveaux de risque</h2><div class="graphe haut"><canvas id="g-niv"></canvas></div></section>
    </div>`;
  z.querySelectorAll('[data-commune]').forEach((tr) => tr.addEventListener('click', () => { filtres.commune = tr.dataset.commune; location.hash = '#/points'; }));
  const parMontant = [...loc].sort((a, b) => b.montant - a.montant);
  graphe(z.querySelector('#g-montant'), {
    type: 'bar', data: { labels: parMontant.map((l) => l.commune), datasets: [{ data: parMontant.map((l) => l.montant), backgroundColor: '#ff7900', borderRadius: 4 }] },
    options: { maintainAspectRatio: false, plugins: { legend: { display: false }, tooltip: { callbacks: { label: (c) => fcfa(c.raw) } } }, scales: { y: axeFcfa, x: sansGrille } },
  });
  const tot = (k) => reseau.points.filter((p) => p.niveau === k).length;
  graphe(z.querySelector('#g-niv'), {
    type: 'doughnut', data: { labels: ['Élevé', 'Modéré', 'Faible'], datasets: [{ data: [tot('eleve'), tot('modere'), tot('faible')], backgroundColor: ['#cd3c14', '#ffb400', '#32c832'], borderColor: '#fff', borderWidth: 2 }] },
    options: { maintainAspectRatio: false, cutout: '62%', plugins: { legend: { position: 'bottom' } } },
  });
}

// ================================================================== points à risque
function vuePoints() {
  const z = racine.querySelector('#contenu');
  const colonnes = [['point_id', 'Point'], ['commune', 'Localité'], ['type', 'Type'], ['niveau', 'Niveau'], ['risques', '7 jours'],
    ['jours_avant_rupture', 'Rupture prévue'], ['montant_a_prevoir', 'À prévoir'], ['autonomie_jours', 'Autonomie'], ['especes', 'Espèces'],
    ['date_manque_uv', 'UV'], ['alertes_non_lues', 'Alertes non lues']];
  const rendu = (garderFocus = false) => {
    const ordreN = { eleve: 0, modere: 1, faible: 2 };
    const val = (p, k) => (k === 'niveau' ? ordreN[p.niveau] : k === 'risques' ? -p.risque_max : k === 'date_manque_uv' ? (p.date_manque_uv || '9') : p[k] ?? 99);
    const pts = pointsFiltres().sort((a, b) => {
      const x = val(a, tri.cle), y = val(b, tri.cle);
      return (x < y ? -1 : x > y ? 1 : b.risque_max - a.risque_max) * tri.sens;
    });
    z.innerHTML = `
      <div class="titre-section">${barreFiltres(true)}<span class="espace"></span>
        <a class="btn contour petit" href="./api/admin/export.csv">${ico('telechargement', 16)} CSV</a></div>
      <section class="carte" style="padding:0">
        <div class="table-wrap" style="max-height:calc(100vh - 250px)"><table class="tab">
          <thead><tr><th><input type="checkbox" id="tout" aria-label="Tout sélectionner" ${pts.length && pts.every((p) => selection.has(p.point_id)) ? 'checked' : ''}></th>
            ${colonnes.map(([k, l]) => `<th class="triable ${['montant_a_prevoir', 'especes', 'alertes_non_lues'].includes(k) ? 'num' : ''}" data-tri="${k}">${esc(l)}${tri.cle === k ? (tri.sens > 0 ? ' ▲' : ' ▼') : ''}</th>`).join('')}</tr></thead>
          <tbody>${pts.map((p) => `<tr class="cliquable" data-point="${esc(p.point_id)}">
            <td><input type="checkbox" class="sel" value="${esc(p.point_id)}" ${selection.has(p.point_id) ? 'checked' : ''} aria-label="Sélectionner ${esc(p.point_id)}"></td>
            <td><b>${esc(p.point_id)}</b></td><td>${esc(p.commune)}</td><td>${esc(p.type)}</td><td>${badgeNiveau(p.niveau)}</td>
            <td><div class="mini-risques" title="Risque de J+1 à J+7">${p.risques.map((r) => `<i style="background:${couleurRisque(r)};opacity:${0.35 + 0.65 * r}"></i>`).join('')}</div></td>
            <td>${p.date_rupture ? `<b>${esc(p.jours_avant_rupture === 1 ? 'Demain' : `${jourCourt(p.date_rupture)} ${dateCourte(p.date_rupture)}`)}</b>` : '<span class="muet">—</span>'}</td>
            <td class="num">${p.montant_a_prevoir ? esc(fcfa(p.montant_a_prevoir)) : '—'}</td>
            <td>${p.autonomie_jours >= 7 ? '7 j +' : p.autonomie_jours === 0 ? '< 1 j' : `${p.autonomie_jours} j`}</td>
            <td class="num">${esc(fcfaCourt(p.especes))}${p.source_solde === 'declaration' ? ' <span class="badge info" title="Solde déclaré par le prestataire">déclaré</span>' : ''}</td>
            <td>${p.date_manque_uv ? `<span class="badge attention">${esc(dateCourte(p.date_manque_uv))}</span>` : '—'}</td>
            <td class="num">${p.alertes_non_lues || ''}</td></tr>`).join('')}</tbody>
        </table></div>
      </section>
      <div class="selection-barre ${selection.size ? '' : 'cache'}" id="barre-sel">
        <b id="nb-sel">${selection.size} point(s) sélectionné(s)</b><span class="espace"></span>
        <button class="btn contour petit" id="b-vider" style="color:#fff;border-color:#fff">Vider</button>
        <button class="btn orange petit" id="b-alerter">${ico('envoi', 15)} Envoyer une alerte</button>
      </div>`;
    brancherFiltres(z, rendu);
    if (garderFocus) { const q = z.querySelector('#f-q'); q.focus(); q.setSelectionRange(q.value.length, q.value.length); }
    z.querySelectorAll('[data-tri]').forEach((th) => th.addEventListener('click', () => {
      tri.sens = tri.cle === th.dataset.tri ? -tri.sens : 1; tri.cle = th.dataset.tri; rendu();
    }));
    const majBarre = () => {
      z.querySelector('#barre-sel').classList.toggle('cache', !selection.size);
      z.querySelector('#nb-sel').textContent = `${selection.size} point(s) sélectionné(s)`;
    };
    z.querySelectorAll('input.sel').forEach((c) => {
      c.addEventListener('click', (e) => e.stopPropagation());
      c.addEventListener('change', () => { if (c.checked) selection.add(c.value); else selection.delete(c.value); majBarre(); });
    });
    z.querySelector('#tout').onchange = (e) => { pts.forEach((p) => (e.target.checked ? selection.add(p.point_id) : selection.delete(p.point_id))); rendu(); };
    z.querySelectorAll('tr[data-point]').forEach((tr) => tr.addEventListener('click', () => ouvrirFiche(tr.dataset.point)));
    z.querySelector('#b-vider').onclick = () => { selection.clear(); rendu(); };
    z.querySelector('#b-alerter').onclick = () => composerAlerte([...selection]);
  };
  rendu();
}

// ================================================================== fiche point (panneau latéral)
async function ouvrirFiche(pid) {
  document.querySelector('.panneau-fond')?.remove();
  const fond = document.createElement('div');
  fond.className = 'panneau-fond';
  fond.innerHTML = `<div class="panneau" role="dialog" aria-modal="true" aria-label="Fiche du point ${esc(pid)}"><div class="vide"><span class="spinner"></span></div></div>`;
  document.body.appendChild(fond);
  const fermer = () => { fond.remove(); if (vueCourante().vue === 'point') history.replaceState(null, '', '#/points'); };
  fond.addEventListener('click', (e) => { if (e.target === fond) fermer(); });
  const panneau = fond.querySelector('.panneau');
  try {
    const f = await api(`./api/admin/points/${encodeURIComponent(pid)}`);
    const p = f.projection, s = f.solde;
    panneau.innerHTML = `
      <div class="entete"><div><h2>${esc(pid)}</h2><span class="petit" style="color:#bbb">${esc(p.commune)} · ${esc(p.type)} · fonds habituel ${esc(fcfa(p.fonds_habituel))}</span></div>
        <span class="espace"></span><button class="btn orange petit" id="f-alerter">${ico('envoi', 15)} Alerter</button>
        <button class="btn contour petit" id="f-fermer" aria-label="Fermer">${ico('croix', 16)}</button></div>
      <div class="corps">
        <section class="statut ${esc(f.conseil.niveau)}"><h2>${esc(f.conseil.titre)}</h2><p style="margin:0">${esc(f.conseil.texte)}</p></section>
        <div class="grille-3">
          <div class="kpi"><div class="val nombre" style="font-size:22px">${esc(fcfaCourt(s.especes))}</div><div class="lib">Espèces ${s.source === 'declaration' ? `déclarées le ${esc(dateHeure(s.declare_le))}` : '(estimation)'}</div></div>
          <div class="kpi"><div class="val nombre" style="font-size:22px">${esc(fcfaCourt(s.uv))}</div><div class="lib">Solde UV ${p.date_manque_uv ? `· court le ${esc(dateCourte(p.date_manque_uv))}` : ''}</div></div>
          <div class="kpi ${p.autonomie_jours <= 1 ? 'alerte' : ''}"><div class="val" style="font-size:22px">${p.autonomie_jours >= 7 ? '7 j +' : p.autonomie_jours === 0 ? '< 1 j' : `${p.autonomie_jours} j`}</div><div class="lib">Autonomie sans réapprovisionnement</div></div>
        </div>
        <section class="carte"><h2>Risque de rupture et retraits prévus (J+1 à J+7)</h2><div class="graphe"><canvas id="g-fiche"></canvas></div></section>
        <section class="carte"><h2>Pourquoi ? Facteurs du jour le plus risqué</h2>
          ${(() => { const j = p.jours.reduce((a, b) => (b.risque > a.risque ? b : a)); return `<p style="margin:0 0 10px"><b>${esc(jourLongMaj(j.date))}</b> · ${esc(pct(j.risque))} ${j.raisons.map((r) => `<span class="puce">${esc(r)}</span>`).join('')}</p>${effetsHtml(j.effets)}`; })()}
        </section>
        <section class="carte"><h2>Calendrier des 30 prochains jours</h2>
          <div class="mini-risques" style="gap:3px;flex-wrap:wrap">${f.calendrier.map((c) => `<i title="${esc(jourLong(c.date))} : ${esc(NIVEAUX[c.niveau])}${c.raisons.length ? ` (${esc(c.raisons.join(', '))})` : ''}"
            style="width:18px;height:26px;background:${couleurNiveau(c.niveau)};opacity:${c.niveau === 'faible' ? 0.25 : 1};${c.source === 'modele' ? 'outline:2px solid #000;outline-offset:-2px' : ''}"></i>`).join('')}</div>
          <p class="petit muet" style="margin:8px 0 0">Cadre noir : prévision du modèle (J+1 à J+7). Ensuite : risque habituel du point selon le calendrier (paie, fêtes, marchés).</p></section>
        <section class="carte"><h2>30 derniers jours</h2><div class="graphe"><canvas id="g-histo"></canvas></div></section>
        <div class="grille-2-egal">
          <section class="carte"><h2>Alertes envoyées</h2>${f.alertes.length ? f.alertes.map((a) => `<div class="voisin"><span class="badge ${esc(a.niveau)}">${esc(NIVEAUX_ALERTE[a.niveau])}</span>
            <div><b>${esc(a.titre)}</b><div class="petit muet">${esc(dateHeure(a.cree_le))} · ${a.lu_le ? 'lue' : 'non lue'}${a.sms ? ` · SMS ${esc(a.sms_statut || '')}` : ''}</div></div></div>`).join('') : '<p class="muet">Aucune.</p>'}</section>
          <section class="carte"><h2>Demandes du point</h2>${f.demandes.length ? f.demandes.map((d) => `<div class="voisin"><span class="badge ${esc(d.statut)}">${esc(STATUTS[d.statut])}</span>
            <div><b>${d.type === 'especes' ? 'Espèces' : 'UV'} · ${esc(fcfa(d.montant))}</b><div class="petit muet">${esc(dateHeure(d.cree_le))}</div></div></div>`).join('') : '<p class="muet">Aucune.</p>'}
            <h3 style="margin-top:14px">Voisins (moins de 3 km)</h3>${f.voisins.map((v) => `<div class="voisin"><span class="pastille ${esc(v.niveau)}"></span><span>${esc(v.point_id)} · ${esc(String(v.distance_km).replace('.', ','))} km</span><span class="espace"></span><span class="petit muet">${esc(pct(v.risque_demain))} demain</span></div>`).join('') || '<p class="muet">Aucun.</p>'}</section>
        </div>
      </div>`;
    panneau.querySelector('#f-fermer').onclick = fermer;
    panneau.querySelector('#f-alerter').onclick = () => composerAlerte([pid], f);
    graphe(panneau.querySelector('#g-fiche'), {
      type: 'bar',
      data: { labels: p.jours.map((j) => `${jourCourt(j.date)} ${dateObj(j.date).getDate()}`),
        datasets: [
          { type: 'line', label: 'Risque de rupture', data: p.jours.map((j) => Math.round(j.risque * 100)), borderColor: '#cd3c14', backgroundColor: '#cd3c14', yAxisID: 'pct', tension: 0.2, pointRadius: 4, borderWidth: 3, order: 0 },
          { type: 'bar', label: 'Retraits prévus', data: p.jours.map((j) => j.retraits_prevus), backgroundColor: '#ff7900', borderRadius: 4, yAxisID: 'm', order: 1 },
          { type: 'bar', label: 'Dépôts prévus', data: p.jours.map((j) => j.depots_prevus), backgroundColor: '#c9c9c9', borderRadius: 4, yAxisID: 'm', order: 2 }] },
      options: { maintainAspectRatio: false, plugins: { legend: { position: 'bottom', labels: { boxWidth: 12 } },
        tooltip: { callbacks: { label: (c) => (c.dataset.yAxisID === 'pct' ? `Risque : ${c.raw} %` : `${c.dataset.label} : ${fcfa(c.raw)}`) } } },
        scales: { m: { ...axeFcfa, position: 'left', beginAtZero: true }, pct: { axis: 'y', position: 'right', min: 0, max: 100, ticks: { callback: (v) => `${v} %` }, grid: { display: false } }, x: sansGrille } },
    });
    graphe(panneau.querySelector('#g-histo'), {
      type: 'bar',
      data: { labels: f.historique.map((h) => dateCourte(h.date)),
        datasets: [{ label: 'Retraits', data: f.historique.map((h) => h.retraits), backgroundColor: f.historique.map((h) => (h.rupture ? '#cd3c14' : '#ff7900')), borderRadius: 3 },
          { label: 'Dépôts', data: f.historique.map((h) => h.depots), backgroundColor: '#c9c9c9', borderRadius: 3 }] },
      options: { maintainAspectRatio: false, plugins: { legend: { position: 'bottom', labels: { boxWidth: 12 } }, tooltip: { callbacks: { label: (c) => `${c.dataset.label} : ${fcfa(c.raw)}`, afterBody: (it) => (f.historique[it[0].dataIndex].rupture ? 'Rupture ce jour-là' : '') } } },
        scales: { y: axeFcfa, x: { ...sansGrille, ticks: { maxTicksLimit: 10 } } } },
    });
  } catch (err) {
    panneau.innerHTML = `<div class="entete"><h2>${esc(pid)}</h2><span class="espace"></span><button class="btn contour petit" id="f-fermer">${ico('croix', 16)}</button></div><div class="vide">${esc(err.message)}</div>`;
    panneau.querySelector('#f-fermer').onclick = fermer;
  }
}

// ================================================================== envoi d'alertes
function composerAlerte(ids, fiche = null) {
  if (!ids.length) return toast('Sélectionnez au moins un point.', true);
  const p = fiche?.projection;
  const modeles = [
    ['Risque de rupture', 'attention', p?.date_rupture ? `Risque de manque d'espèces ${p.jours_avant_rupture === 1 ? 'demain' : jourLong(p.date_rupture)}` : "Risque de manque d'espèces",
      p?.date_rupture ? `Forte demande de retraits attendue. Prévoyez au moins ${fcfa(p.montant_a_prevoir)} de plus que votre fonds habituel, dès le matin.` : 'Forte demande de retraits attendue ces prochains jours : renforcez votre caisse dès le matin.'],
    ['Fin de mois', 'attention', 'Fin de mois : forte demande de retraits', 'La période de paie arrive. Renforcez votre caisse et votre solde UV dès le 25.'],
    ['Veille de fête', 'urgent', 'Veille de fête : retraits très élevés attendus', 'Les veilles de fête multiplient les retraits. Approvisionnez votre caisse la veille au soir.'],
    ['Passage prévu', 'info', 'Réapprovisionnement programmé', "Un agent de distribution passera à votre point. Merci d'être présent."],
  ];
  const b = ouvrirModale(`
    <h2>Envoyer une alerte · ${ids.length} point${ids.length > 1 ? 's' : ''}</h2>
    <p class="muet petit" style="margin:-6px 0 12px">${esc(ids.slice(0, 8).join(', '))}${ids.length > 8 ? '…' : ''}</p>
    <div class="modeles-msg">${modeles.map(([l], i) => `<button type="button" class="btn contour petit" data-m="${i}">${esc(l)}</button>`).join('')}</div>
    <form id="f-alerte">
      <div class="champ"><label for="a-titre">Titre</label><input id="a-titre" maxlength="120" required value="${esc(modeles[0][2])}"></div>
      <div class="champ"><label for="a-msg">Message</label><textarea id="a-msg" rows="4" maxlength="600" required>${esc(modeles[0][3])}</textarea></div>
      <div class="champ"><label for="a-niv">Niveau</label><select id="a-niv">${Object.entries(NIVEAUX_ALERTE).map(([k, l]) => `<option value="${k}" ${k === 'attention' ? 'selected' : ''}>${esc(l)}</option>`).join('')}</select></div>
      <label class="case"><input type="checkbox" id="a-sms"> Envoyer aussi par SMS <span class="muet petit">(${etat.parametres.sms === 'simulation' ? 'mode simulation : aucun SMS réel' : esc(etat.parametres.sms)})</span></label>
      <div class="actions"><button type="button" class="btn contour" data-fermer>Annuler</button><button class="btn orange" type="submit">${ico('envoi', 16)} Envoyer</button></div>
    </form>`);
  b.querySelectorAll('[data-m]').forEach((x) => x.addEventListener('click', () => {
    const m = modeles[Number(x.dataset.m)];
    b.querySelector('#a-titre').value = m[2]; b.querySelector('#a-msg').value = m[3]; b.querySelector('#a-niv').value = m[1];
  }));
  b.querySelector('#f-alerte').addEventListener('submit', async (e) => {
    e.preventDefault();
    try {
      const r = await api('./api/admin/alertes', { methode: 'POST', corps: { point_ids: ids, titre: b.querySelector('#a-titre').value,
        message: b.querySelector('#a-msg').value, niveau: b.querySelector('#a-niv').value, sms: b.querySelector('#a-sms').checked } });
      fermerModale(); selection.clear();
      toast(`${r.envoyees} alerte(s) envoyée(s)${Object.keys(r.sms).length ? ` · SMS : ${Object.entries(r.sms).map(([k, v]) => `${v} ${k}`).join(', ')}` : ''}.`);
      reseau = null;
      if (vueCourante().vue === 'points') { await chargerReseau(false); vuePoints(); }
    } catch (err) { toast(err.message, true); }
  });
}

async function vueAlertes() {
  const z = racine.querySelector('#contenu');
  const communes = etat.utilisateur.communes || [...new Set((reseau?.points || []).map((p) => p.commune))].sort();
  const journal = await api('./api/admin/alertes');
  z.innerHTML = `
    <section class="carte">
      <h2>Alertes automatiques à partir des prévisions</h2>
      <p class="muet" style="margin:0 0 12px">Le modèle repère les points dont le risque dépasse le seuil dans les prochains jours. Vérifiez l’aperçu, puis envoyez en un clic. Un point déjà alerté pour le même jour n’est pas alerté deux fois.</p>
      <form id="f-auto" class="filtres" style="align-items:flex-end">
        <div class="champ" style="margin:0"><label for="r-seuil">Seuil de risque</label><select id="r-seuil" class="select">${[0.4, 0.5, 0.6, 0.7, 0.8].map((v) => `<option value="${v}" ${v === etat.parametres.seuil_alerte ? 'selected' : ''}>${v * 100} %</option>`).join('')}</select></div>
        <div class="champ" style="margin:0"><label for="r-h">Horizon</label><select id="r-h" class="select">${[1, 2, 3, 5, 7].map((h) => `<option value="${h}" ${h === 2 ? 'selected' : ''}>${h === 1 ? 'demain' : `${h} prochains jours`}</option>`).join('')}</select></div>
        <div class="champ" style="margin:0"><label for="r-com">Localité</label><select id="r-com" class="select"><option value="">${etat.utilisateur.communes ? 'Tout mon périmètre' : 'Tout le réseau'}</option>${communes.map((c) => `<option>${esc(c)}</option>`).join('')}</select></div>
        <label class="case" style="margin-bottom:10px"><input type="checkbox" id="r-uv" checked> Inclure les manques d’UV</label>
        <label class="case" style="margin-bottom:10px"><input type="checkbox" id="r-sms"> SMS</label>
        <button class="btn contour" type="submit" style="margin-bottom:2px">Aperçu</button>
      </form>
      <div id="apercu" style="margin-top:14px"></div>
    </section>
    <section class="carte" style="padding:0">
      <div class="titre-section" style="padding:16px 16px 0"><h2>Journal des alertes</h2><span class="espace"></span><span class="muet petit">${journal.length} alerte(s) · ${journal.filter((a) => a.lu_le).length} lue(s)</span></div>
      <div class="table-wrap" style="max-height:480px"><table class="tab"><thead><tr><th>Envoyée</th><th>Point</th><th>Localité</th><th>Alerte</th><th>Niveau</th><th>Origine</th><th>SMS</th><th>Lecture</th></tr></thead>
        <tbody>${journal.map((a) => `<tr class="cliquable" data-point="${esc(a.point_id)}"><td class="petit">${esc(dateHeure(a.cree_le))}</td><td><b>${esc(a.point_id)}</b></td><td>${esc(a.commune)}</td>
          <td>${esc(a.titre)}</td><td><span class="badge ${esc(a.niveau)}">${esc(NIVEAUX_ALERTE[a.niveau])}</span></td><td>${a.origine === 'automatique' ? 'Modèle' : esc(a.auteur || 'Manuelle')}</td>
          <td class="petit">${a.sms ? esc(a.sms_statut || '') : '—'}</td><td>${a.lu_le ? `<span class="badge faible">lue</span>` : '<span class="badge neutre">non lue</span>'}</td></tr>`).join('') || '<tr><td colspan="8" class="vide">Aucune alerte envoyée.</td></tr>'}</tbody></table></div>
    </section>`;
  z.querySelectorAll('tr[data-point]').forEach((tr) => tr.addEventListener('click', () => ouvrirFiche(tr.dataset.point)));
  const regle = () => ({ seuil: Number(z.querySelector('#r-seuil').value), horizon_max: Number(z.querySelector('#r-h').value),
    communes: z.querySelector('#r-com').value ? [z.querySelector('#r-com').value] : null, inclure_uv: z.querySelector('#r-uv').checked, sms: z.querySelector('#r-sms').checked });
  z.querySelector('#f-auto').addEventListener('submit', async (e) => {
    e.preventDefault();
    const zone = z.querySelector('#apercu');
    zone.innerHTML = '<span class="spinner mini"></span> Calcul…';
    try {
      const items = await api('./api/admin/alertes/apercu', { methode: 'POST', corps: regle() });
      zone.innerHTML = items.length ? `
        <div class="ligne-flex" style="margin-bottom:10px"><b>${items.length} alerte(s) prête(s)</b><span class="espace"></span>
          <button class="btn orange" id="b-envoi-auto">${ico('envoi', 16)} Envoyer les ${items.length} alertes</button></div>
        <div class="table-wrap" style="max-height:340px"><table class="tab"><thead><tr><th>Point</th><th>Localité</th><th>Jour</th><th>Risque</th><th>Message</th></tr></thead>
          <tbody>${items.map((i) => `<tr><td><b>${esc(i.point_id)}</b></td><td>${esc(i.commune)}</td><td>${esc(jourLongMaj(i.date_concernee))}</td>
            <td>${i.risque != null ? esc(pct(i.risque)) : '<span class="badge attention">UV</span>'}</td><td class="petit"><b>${esc(i.titre)}</b><br>${esc(i.message)}</td></tr>`).join('')}</tbody></table></div>`
        : '<div class="vide">Aucun point ne dépasse ce seuil sur cet horizon (ou ils ont déjà été alertés).</div>';
      const b = zone.querySelector('#b-envoi-auto');
      if (b) b.onclick = async () => {
        b.disabled = true;
        try {
          const r = await api('./api/admin/alertes/auto', { methode: 'POST', corps: regle() });
          toast(`${r.envoyees} alerte(s) envoyée(s) aux prestataires.`);
          reseau = null; vueAlertes();
        } catch (err) { toast(err.message, true); b.disabled = false; }
      };
    } catch (err) { zone.innerHTML = `<div class="message-erreur">${esc(err.message)}</div>`; }
  });
}

// ================================================================== demandes
async function vueDemandes() {
  const z = racine.querySelector('#contenu');
  const dem = await api('./api/admin/demandes');
  z.innerHTML = `<section class="carte" style="padding:0">
    <div class="titre-section" style="padding:16px 16px 0"><h2>Demandes de réapprovisionnement des prestataires</h2><span class="espace"></span>
      <span class="muet petit">${dem.filter((d) => d.statut === 'nouvelle').length} nouvelle(s)</span></div>
    <div class="table-wrap"><table class="tab"><thead><tr><th>Reçue</th><th>Point</th><th>Localité</th><th>Type</th><th class="num">Montant</th><th>Pour le</th><th>Message</th><th>Statut</th><th>Action</th></tr></thead>
      <tbody>${dem.map((d) => `<tr><td class="petit">${esc(dateHeure(d.cree_le))}</td><td><a href="#/point/${encodeURIComponent(d.point_id)}"><b>${esc(d.point_id)}</b></a></td><td>${esc(d.commune)}</td>
        <td>${d.type === 'especes' ? 'Espèces' : 'UV'}</td><td class="num">${esc(fcfa(d.montant))}</td><td>${d.date_souhaitee ? esc(dateCourte(d.date_souhaitee)) : '—'}</td>
        <td class="petit">${esc(d.message || '')}${d.reponse ? `<br><b>Réponse :</b> ${esc(d.reponse)}` : ''}</td><td><span class="badge ${esc(d.statut)}">${esc(STATUTS[d.statut])}</span></td>
        <td>${['nouvelle', 'planifiee'].includes(d.statut) ? `<button class="btn petit" data-traiter="${d.id}">Traiter</button>` : ''}</td></tr>`).join('') || '<tr><td colspan="9" class="vide">Aucune demande pour le moment.</td></tr>'}</tbody></table></div></section>`;
  z.querySelectorAll('[data-traiter]').forEach((bt) => bt.addEventListener('click', () => {
    const d = dem.find((x) => x.id === Number(bt.dataset.traiter));
    const b = ouvrirModale(`<h2>Demande de ${esc(d.point_id)} · ${esc(fcfa(d.montant))}</h2>
      <form id="f-tr"><div class="champ"><label for="t-st">Décision</label><select id="t-st"><option value="planifiee">Planifier un passage</option><option value="livree">Marquer comme livrée</option><option value="refusee">Refuser</option></select></div>
      <div class="champ"><label for="t-rep">Réponse au prestataire</label><textarea id="t-rep" rows="3" maxlength="500" placeholder="Ex. : passage du distributeur demain avant 8 h"></textarea></div>
      <div class="actions"><button type="button" class="btn contour" data-fermer>Annuler</button><button class="btn orange" type="submit">Valider</button></div></form>`);
    b.querySelector('#f-tr').addEventListener('submit', async (e) => {
      e.preventDefault();
      try {
        await api(`./api/admin/demandes/${d.id}`, { methode: 'POST', corps: { statut: b.querySelector('#t-st').value, reponse: b.querySelector('#t-rep').value || null } });
        fermerModale(); toast('Demande mise à jour : le prestataire est notifié.'); reseau = null; route();
      } catch (err) { toast(err.message, true); }
    });
  }));
}

// ================================================================== rééquilibrage
async function vueReequilibrage() {
  const z = racine.querySelector('#contenu');
  const h = Number(sessionStorage.getItem('reeq_h') || 1);
  const km = Number(sessionStorage.getItem('reeq_km') || 3), seuil = Number(sessionStorage.getItem('reeq_seuil') || 0.5);
  const recos = await api(`./api/admin/reequilibrage?horizon=${h}&km=${km}&seuil_itl=${seuil}`);
  const ref = etat.parametres.date_reference;
  z.innerHTML = `<section class="carte">
    <div class="titre-section"><h2>Transferts de cash entre points voisins</h2><span class="espace"></span>
      <select class="select" id="r-hz">${[1, 2, 3, 4, 5, 6, 7].map((x) => `<option value="${x}" ${x === h ? 'selected' : ''}>J+${x}</option>`).join('')}</select></div>
    <p class="muet" style="margin:0 0 12px">Pour chaque point en tension, le point voisin disposant d’un excédent prévu. À défaut, le super-distributeur.</p>
    <div class="filtres" style="margin-bottom:12px">
      <label class="muet petit" style="min-width:230px">Distance maximale : <b>${String(km).replace('.', ',')} km</b><input type="range" id="r-km" min="0.5" max="10" step="0.5" value="${km}" style="width:100%;accent-color:var(--orange)"></label>
      <label class="muet petit" style="min-width:230px">Point en tension à partir de <b>${Math.round(seuil * 100)} %</b> de risque<input type="range" id="r-seuil" min="0.05" max="0.95" step="0.05" value="${seuil}" style="width:100%;accent-color:var(--orange)"></label>
      <span class="muet petit">${recos.length} transfert(s) · ${fcfa(recos.reduce((a, r) => a + (r.montant_fcfa || 0), 0))} au total</span></div>
    <div class="table-wrap"><table class="tab"><thead><tr><th>Point en tension</th><th>Localité</th><th>Risque</th><th>Point donneur</th><th class="num">Distance</th><th class="num">Montant</th></tr></thead>
      <tbody>${recos.map((r) => `<tr><td><a href="#/point/${encodeURIComponent(r.point_en_tension)}"><b>${esc(r.point_en_tension)}</b></a></td><td>${esc(r.commune)}</td><td>${esc(pct(r.ITL))}</td>
        <td>${esc(r.point_donneur)}</td><td class="num">${r.distance_km != null ? `${esc(String(r.distance_km).replace('.', ','))} km` : '—'}</td><td class="num">${esc(fcfa(r.montant_fcfa))}</td></tr>`).join('')
        || `<tr><td colspan="6" class="vide">Aucun transfert nécessaire le ${esc(jourLong(ref))} + ${h} j.</td></tr>`}</tbody></table></div></section>`;
  z.querySelector('#r-hz').onchange = (e) => { sessionStorage.setItem('reeq_h', e.target.value); vueReequilibrage(); };
  z.querySelector('#r-km').onchange = (e) => { sessionStorage.setItem('reeq_km', e.target.value); vueReequilibrage(); };
  z.querySelector('#r-seuil').onchange = (e) => { sessionStorage.setItem('reeq_seuil', e.target.value); vueReequilibrage(); };
}

// ================================================================== zones agricoles
async function vueRural() {
  const z = racine.querySelector('#contenu');
  const r = await api('./api/admin/rural');
  const locs = r.localites;
  z.innerHTML = `
    <section class="carte"><h2>Indice de Potentiel Saisonnier (IPS) · semaines à venir</h2>
      <p class="muet" style="margin:0 0 12px">Zones de production (cacao, anacarde) : intensité attendue de l’activité agricole et besoin de liquidité prévu par le modèle, pour préparer l’approvisionnement des points ruraux.</p>
      <div class="graphe haut"><canvas id="g-ips"></canvas></div></section>
    <section class="carte" style="padding:0"><div class="table-wrap"><table class="tab"><thead><tr><th>Localité</th><th>Zone</th><th>Filière</th><th>IPS max</th><th class="num">Besoin de liquidité prévu (période)</th></tr></thead>
      <tbody>${locs.map((l) => `<tr><td><b>${esc(l.localite)}</b></td><td>${esc(l.zone)}</td><td>${esc(l.filiere)}</td>
        <td><div class="ligne-flex"><div class="barre" style="width:110px"><span style="width:${Math.min(100, l.ips_max)}%"></span></div><b class="nombre">${esc(String(l.ips_max).replace('.', ','))}</b></div></td>
        <td class="num">${esc(fcfa(l.besoin_total))}</td></tr>`).join('')}</tbody></table></div></section>
    <div id="rural-detail" style="margin-top:16px"></div>`;
  sectionRuralDetail(z.querySelector('#rural-detail'));
  const couleurs = ['#ff7900', '#000000', '#4bb4e6', '#32c832', '#a885d8', '#ffb400', '#cd3c14', '#8f8f8f'];
  graphe(z.querySelector('#g-ips'), {
    type: 'line',
    data: { labels: (locs[0]?.semaines || []).map((s) => `sem. ${dateCourte(s)}`),
      datasets: locs.slice(0, 8).map((l, i) => ({ label: l.localite, data: l.ips, borderColor: couleurs[i], backgroundColor: couleurs[i], tension: 0.25, pointRadius: 3 })) },
    options: { maintainAspectRatio: false, plugins: { legend: { position: 'bottom', labels: { boxWidth: 12 } } }, scales: { y: { min: 0, max: 100, grid: { color: '#eee' } }, x: sansGrille } },
  });
}

// ================================================================== paramètres
function vueParametres() {
  const z = racine.querySelector('#contenu');
  const pa = etat.parametres, admin = etat.utilisateur.role === 'admin';
  z.innerHTML = `<div class="grille-2-egal">
    <section class="carte"><h2>Simulation</h2>
      <form id="f-param">
        <div class="champ"><label for="p-date">Date de référence (« aujourd’hui »)</label>
          <input id="p-date" type="date" min="${esc(pa.date_min)}" max="${esc(pa.date_max)}" value="${esc(pa.date_reference)}" ${admin ? '' : 'disabled'}>
          <span class="aide">Le modèle a été entraîné jusqu’au 30 juin 2026 : les dates proposées (juillet → octobre 2026) n’ont jamais été vues à l’entraînement. Astuce : comparez une fin de mois (23 oct.) et un milieu de mois (10 sept.).</span></div>
        <div class="champ"><label for="p-seuil">Seuil d’alerte (risque de rupture)</label>
          <select id="p-seuil" ${admin ? '' : 'disabled'}>${[0.3, 0.4, 0.5, 0.6, 0.7, 0.8].map((v) => `<option value="${v}" ${v === pa.seuil_alerte ? 'selected' : ''}>${v * 100} %</option>`).join('')}</select>
          <span class="aide">Au-dessus de ce seuil, un jour est compté « à risque » et peut déclencher une alerte automatique.</span></div>
        ${admin ? '<button class="btn orange" type="submit">Enregistrer et recalculer</button>' : '<p class="muet">Seul l’administrateur peut modifier ces réglages.</p>'}
      </form></section>
    <section class="carte"><h2>À propos des prévisions</h2>
      <p>Pour chaque point et chaque jour de J+1 à J+7, le modèle XGBoost prévoit les retraits à partir du calendrier (paie, fêtes, marchés), du flux de population prévu et de l’historique du point.</p>
      <p>Le <b>risque de rupture</b> est la probabilité que les retraits dépassent les espèces disponibles le matin plus la moitié des dépôts du jour, calibrée sur des données de validation. À J+1, il utilise le solde réel du point (déclaré ou estimé). Les jours suivants, il suppose que le point repart de son fonds habituel.</p>
      <p>L’<b>autonomie</b> indique combien de jours le solde actuel tient sans aucun réapprovisionnement.</p>
      <p class="muet petit">SMS : ${pa.sms === 'simulation' ? 'mode démonstration : aucun message n’est réellement envoyé.' : esc(pa.sms)}</p></section></div>`;
  const f = z.querySelector('#f-param');
  if (admin) f.addEventListener('submit', async (e) => {
    e.preventDefault();
    try {
      etat.parametres = await api('./api/admin/parametres', { methode: 'POST', corps: { date_reference: z.querySelector('#p-date').value, seuil_alerte: Number(z.querySelector('#p-seuil').value) } });
      reseau = null; toast('Paramètres enregistrés : prévisions recalculées.'); location.hash = '#/reseau';
    } catch (err) { toast(err.message, true); }
  });
}

export { dateCourte, jourLong };


// ================================================================== territoires et villages (données Flux Vision + OpenStreetMap)
const terr = { zone: 'pays', type: '', sp: '', q: '', rayon: 1.5 };
const T_LIB = { commune: 'Commune d’Abidjan', city: 'Ville', town: 'Ville moyenne', village: 'Village', hamlet: 'Hameau' };
const T_COUL = { commune: '#1a7fb5', city: '#cd3c14', town: '#ff7900', village: '#32c832', hamlet: '#8f8f8f' };

function vueTerritoires() {
  const z = racine.querySelector('#contenu');
  z.innerHTML = `
    <div class="titre-section"><div class="filtres">
      <select class="select" id="t-zone" aria-label="Étendue"><option value="pays">Côte d’Ivoire entière</option><option value="abidjan">Abidjan et périphérie</option></select>
      <select class="select" id="t-type" aria-label="Type de lieu"><option value="">Tous les types</option>${Object.entries(T_LIB).map(([k, l]) => `<option value="${k}">${esc(l)}</option>`).join('')}</select>
      <select class="select" id="t-sp" aria-label="Sous-préfecture"><option value="">Toutes les sous-préfectures</option></select>
      <input class="select" id="t-q" type="search" placeholder="Rechercher par nom…" style="min-width:200px">
      <label class="ligne-flex petit" style="gap:6px">Rayon de rattachement <input type="range" id="t-rayon" min="0.3" max="5" step="0.1" style="accent-color:var(--orange)"> <b id="t-rayon-v" class="nombre"></b></label>
    </div><span class="espace"></span><a class="btn contour petit" id="t-csv" href="#">${ico('telechargement', 16)} Exporter (CSV)</a></div>
    <div id="t-corps"><div class="vide"><span class="spinner"></span><p>Chargement des territoires…</p></div></div>`;
  const val = (id) => z.querySelector(id);
  val('#t-zone').value = terr.zone; val('#t-type').value = terr.type; val('#t-q').value = terr.q; val('#t-rayon').value = terr.rayon;
  val('#t-rayon-v').textContent = `${terr.rayon.toFixed(1)} km`;
  let derniere = null, minuterie = null;
  const charger = async () => {
    const corps = val('#t-corps');
    try {
      const r = await api('./api/admin/territoires?' + new URLSearchParams(Object.entries({ zone: terr.zone, type_lieu: terr.type, sous_prefecture: terr.sp, q: terr.q, rayon: terr.rayon }).filter(([, v]) => v !== '' && v != null)));
      derniere = r;
      const sel = val('#t-sp');
      sel.innerHTML = '<option value="">Toutes les sous-préfectures</option>' + r.sous_prefectures.map((n) => `<option ${terr.sp === n ? 'selected' : ''}>${esc(n)}</option>`).join('');
      afficher(r);
    } catch (err) {
      corps.innerHTML = `<div class="message-erreur">${esc(err.message)}</div><p class="muet petit">Les données de fréquentation Flux Vision ne sont pas disponibles pour le moment.</p>`;
    }
  };
  const afficher = (r) => {
    const corps = val('#t-corps'), loc = r.localites, nCom = loc.filter((l) => l.type_lieu === 'commune').length;
    const osm = loc.length - nCom, cov = loc.filter((l) => l.type_lieu !== 'commune' && l.couvert).length;
    const pres = loc.filter((l) => l.type_lieu === 'commune').reduce((t, l) => t + (l.presence || 0), 0);
    if (carte) { carte.remove(); carte = null; }
    corps.innerHTML = `
      <div class="grille-kpi" style="grid-template-columns:repeat(4,minmax(0,1fr))">
        <div class="kpi orange"><div class="val nombre">${nombre(nCom)}</div><div class="lib">communes d’Abidjan</div></div>
        <div class="kpi"><div class="val nombre">${nombre(osm)}</div><div class="lib">villes et villages (OpenStreetMap)</div></div>
        <div class="kpi attention"><div class="val nombre">${nombre(cov)}</div><div class="lib">couverts par Flux Vision (≤ ${terr.rayon.toFixed(1)} km d’un hexagone)</div></div>
        <div class="kpi orange"><div class="val nombre">${nombre(pres)}</div><div class="lib">personnes présentes dans les communes (estimation du jour)</div></div>
      </div>
      <div class="grille-2">
        <section class="carte">
          <div class="titre-section"><h2>Carte des territoires</h2><span class="espace"></span>
            <div class="legende">${Object.entries(T_LIB).map(([k, l]) => `<span><span class="pastille" style="background:${T_COUL[k]}"></span>${esc(l)}</span>`).join('')}</div></div>
          <div id="carte-terr"></div>
        </section>
        <section class="carte">
          <h2>Lieux (${nombre(loc.length)})</h2>
          <div class="table-wrap" style="max-height:470px"><table class="tab">
            <thead><tr><th>Nom</th><th>Type</th><th>Sous-préfecture</th><th class="num">Personnes</th></tr></thead>
            <tbody>${loc.slice(0, 300).map((l) => `<tr><td><b>${esc(l.nom)}</b></td><td>${esc(T_LIB[l.type_lieu] || l.type_lieu)}</td><td>${esc(l.sous_prefecture)}</td>
              <td class="num">${l.masque ? '<span class="muet petit">masqué</span>' : l.presence == null ? '—' : nombre(l.presence)}</td></tr>`).join('')}</tbody>
          </table></div>
          ${loc.length > 300 ? '<p class="muet petit">300 premiers lieux affichés (les plus fréquentés d’abord) : l’export CSV contient tout.</p>' : ''}
        </section>
      </div>
      <div class="grille-2-egal">
        <section class="carte"><h2>Fréquentation par sous-préfecture (12 premières)</h2><div class="graphe haut"><canvas id="g-terr"></canvas></div></section>
        <section class="carte"><h2>Synthèse par sous-préfecture</h2>
          <div class="table-wrap" style="max-height:300px"><table class="tab">
            <thead><tr><th>Sous-préfecture</th><th class="num">Lieux</th><th class="num">Couverts</th><th class="num">Fréquentation</th></tr></thead>
            <tbody>${r.resume.map((x) => `<tr><td><b>${esc(x.sous_prefecture)}</b></td><td class="num">${nombre(x.n_localites)}</td><td class="num">${nombre(x.n_couvertes)}</td><td class="num">${nombre(x.presence)}</td></tr>`).join('')}</tbody>
          </table></div></section>
      </div>
      <p class="muet petit">Positions OpenStreetMap (observées). Fréquentation : données Flux Vision <b>simulées</b>, hexagones de moins de 50 personnes masqués. Les lieux plus loin qu’un hexagone que le rayon choisi sont « hors couverture ».</p>`;
    const el = corps.querySelector('#carte-terr');
    if (window.L && el) {
      carte = L.map(el, { zoomControl: true, preferCanvas: true }).setView([7.5, -5.5], 6);
      L.tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png', { maxZoom: 18, attribution: '© OpenStreetMap' }).addTo(carte);
      const pts = [];
      [...loc].sort((a, b) => (a.type_lieu === 'commune') - (b.type_lieu === 'commune')).forEach((l) => {
        if (l.lat == null) return;
        const com = l.type_lieu === 'commune';
        L.circleMarker([l.lat, l.lon], { radius: com ? 10 : l.couvert ? 6 : 4, color: '#fff', weight: 1, fillColor: T_COUL[l.type_lieu] || '#8f8f8f', fillOpacity: 0.9 })
          .bindTooltip(`<b>${esc(l.nom)}</b> · ${esc(T_LIB[l.type_lieu] || l.type_lieu)}<br>` + (com || l.couvert
            ? (l.masque ? 'Valeur masquée (< 50 personnes)' : `Fréquentation : ${esc(nombre(l.presence))} personnes`) + (com ? '' : `<br>Hexagone le plus proche : ${esc(l.commune)} (${l.dist_km} km)`)
            : `Hors couverture Flux Vision (${l.dist_km} km)`)).addTo(carte);
        pts.push([l.lat, l.lon]);
      });
      if (pts.length) carte.fitBounds(L.latLngBounds(pts).pad(0.06));
    }
    const top = r.resume.slice(0, 12);
    graphe(corps.querySelector('#g-terr'), {
      type: 'bar', data: { labels: top.map((x) => x.sous_prefecture), datasets: [{ data: top.map((x) => x.presence), backgroundColor: '#ff7900', borderRadius: 4 }] },
      options: { maintainAspectRatio: false, plugins: { legend: { display: false }, tooltip: { callbacks: { label: (c) => `${nombre(c.raw)} personnes` } } }, scales: { x: sansGrille, y: { beginAtZero: true } } },
    });
  };
  val('#t-zone').onchange = (e) => { terr.zone = e.target.value; terr.sp = ''; charger(); };
  val('#t-type').onchange = (e) => { terr.type = e.target.value; charger(); };
  val('#t-sp').onchange = (e) => { terr.sp = e.target.value; charger(); };
  val('#t-q').oninput = (e) => { terr.q = e.target.value; clearTimeout(minuterie); minuterie = setTimeout(charger, 350); };
  val('#t-rayon').oninput = (e) => { terr.rayon = Number(e.target.value); val('#t-rayon-v').textContent = `${terr.rayon.toFixed(1)} km`; clearTimeout(minuterie); minuterie = setTimeout(charger, 350); };
  val('#t-csv').onclick = (e) => {
    e.preventDefault(); if (!derniere) return;
    const cols = ['nom', 'type_lieu', 'sous_prefecture', 'commune', 'lat', 'lon', 'dist_km', 'couvert', 'presence'];
    const csv = [cols.join(';'), ...derniere.localites.map((l) => cols.map((c) => String(l[c] ?? '').replace(/;/g, ',')).join(';'))].join('\n');
    const a = document.createElement('a'); a.href = URL.createObjectURL(new Blob(['\ufeff' + csv], { type: 'text/csv;charset=utf-8' })); a.download = 'territoires.csv'; a.click();
  };
  charger();
}
