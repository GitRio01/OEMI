// Espace prestataire Orange Money : vue mobile (responsive), un seul point de service.
import {
  api, esc, ico, jourLongMaj, fcfa, fcfaCourt, pct, jourLong, jourCourt, dateCourte, dateHeure, dateObj, badgeNiveau, NIVEAUX,
  NIVEAUX_ALERTE, STATUTS, toast, ouvrirModale, fermerModale, graphe, axeFcfa, sansGrille, effetsHtml, couleurRisque,
} from './ui.js';
import { deconnexion } from './app.js';

let racine, etat, donnees = null, jourSel = 0, calSel = null;
const ONGLETS = [['accueil', 'Accueil', 'maison'], ['calendrier', 'Jours à risque', 'calendrier'], ['alertes', 'Alertes', 'cloche'], ['demandes', 'Demandes', 'boite']];

export function demarrerAgent(el, e) {
  racine = el; etat = e;
  window.onhashchange = afficher;
  if (!location.hash.startsWith('#/')) location.hash = '#/accueil';
  charger();
}

async function charger() {
  try {
    donnees = await api('./api/agent/tableau');
    jourSel = Math.max(0, donnees.projection.jours.findIndex((j) => j.date === donnees.projection.date_rupture));
    afficher();
  } catch (err) {
    racine.innerHTML = `<div class="vide">${esc(err.message)}</div>`;
  }
}

function onglet() { return (location.hash.match(/^#\/(\w+)/) || [])[1] || 'accueil'; }

function afficher() {
  if (!donnees) return;
  const o = onglet();
  const nonLues = donnees.alertes_non_lues;
  const p = donnees.projection;
  racine.innerHTML = `
  <div class="agent">
    <div class="bandeau-demo">Données <b>simulées</b> · aujourd’hui = ${esc(jourLong(donnees.date_reference))} 2026</div>
    <header class="agent-haut">
      <img class="logo petit" src="./static/img/orange-logo.png" alt="Orange">
      <div><b>${esc(p.point_id)}</b><small>${esc(p.commune)} · ${esc(p.type)}</small></div>
      <span class="espace"></span>
      <button class="cloche" id="b-cloche" aria-label="Alertes (${nonLues} non lues)">${ico('cloche', 22)}${nonLues ? `<span class="compte">${nonLues}</span>` : ''}</button>
      <button class="cloche" id="b-sortie" aria-label="Se déconnecter">${ico('sortie', 21)}</button>
    </header>
    <main class="agent-corps" id="corps"></main>
    <nav class="nav-bas">${ONGLETS.map(([k, l, i]) => `<a href="#/${k}" class="${o === k ? 'actif' : ''}">${ico(i, 22)}${esc(l)}${k === 'alertes' && nonLues ? `<span class="compte">${nonLues}</span>` : ''}</a>`).join('')}</nav>
  </div>`;
  racine.querySelector('#b-cloche').onclick = () => { location.hash = '#/alertes'; };
  racine.querySelector('#b-sortie').onclick = deconnexion;
  const corps = racine.querySelector('#corps');
  ({ accueil: vueAccueil, calendrier: vueCalendrier, alertes: vueAlertes, demandes: vueDemandes }[o] || vueAccueil)(corps);
  window.scrollTo(0, 0);
}

// ================================================================== accueil
function vueAccueil(corps) {
  const p = donnees.projection, c = donnees.conseil, s = donnees.solde;
  const ref = donnees.date_reference;
  const auto = p.date_epuisement
    ? `Sans recharger, vos espèces actuelles tiennent <b>${p.autonomie_jours === 0 ? 'moins d’une journée' : `${p.autonomie_jours} jour${p.autonomie_jours > 1 ? 's' : ''}`}</b> (jusqu’au ${esc(jourLong(p.date_epuisement))}).`
    : 'Vos espèces actuelles couvrent les 7 prochains jours, même sans recharger.';
  corps.innerHTML = `
    <section class="statut ${esc(c.niveau)}">
      <h2>${esc(c.titre)}</h2>
      <p>${esc(c.texte)}</p>
      ${p.date_rupture ? `<button class="btn" id="b-demande-rapide">${ico('boite', 18)} Demander ${esc(fcfa(p.montant_a_prevoir))}</button>` : ''}
    </section>

    <section class="carte">
      <div class="titre-section"><h2>Mon solde</h2><span class="espace"></span>
        <button class="btn contour petit" id="b-solde">${ico('maj', 16)} Mettre à jour</button></div>
      <div class="soldes">
        <div class="solde"><div class="lib">Espèces en caisse</div><div class="val nombre">${esc(fcfa(s.especes))}</div></div>
        <div class="solde"><div class="lib">Solde électronique (UV)</div><div class="val nombre">${esc(fcfa(s.uv))}</div></div>
      </div>
      <p class="petit muet" style="margin:10px 0 0">${s.source === 'declaration' ? `Déclaré le ${esc(dateHeure(s.declare_le))}.` : 'Solde estimé pour la démonstration : mettez-le à jour pour une prévision exacte.'}
        Fonds habituel : ${esc(fcfa(p.fonds_habituel))}.</p>
      <p style="margin:10px 0 0">${auto}</p>
      ${p.date_manque_uv ? `<p style="margin:8px 0 0"><span class="badge attention">UV</span> Les dépôts attendus ${esc(jourLong(p.date_manque_uv))} dépasseront votre solde électronique : prévoyez environ <b>${esc(fcfa(p.montant_uv_a_prevoir))}</b> d’UV.</p>` : ''}
    </section>

    <section class="carte">
      <div class="titre-section"><h2>Les 7 prochains jours</h2><span class="espace"></span><span class="petit muet">modèle IA</span></div>
      <div class="jours7">${p.jours.map((j, i) => `
        <button class="jour ${esc(j.niveau)} ${i === jourSel ? 'sel' : ''}" data-i="${i}" aria-label="${esc(jourLong(j.date))} : ${esc(NIVEAUX[j.niveau])}">
          <div class="jn">${esc(jourCourt(j.date))}</div><div class="jd">${dateObj(j.date).getDate()}</div><div class="jp">${esc(pct(j.risque))}</div>
        </button>`).join('')}</div>
      <div class="detail-jour" id="detail-jour"></div>
    </section>

    <section class="carte">
      <h2>Retraits et dépôts attendus</h2>
      <div class="graphe"><canvas id="g-agent-flux"></canvas></div>
      <p class="petit muet" style="margin:8px 0 0">Barres : retraits (orange) et dépôts (gris) prévus chaque jour. Ligne : espèces disponibles le matin si vous repartez de votre fonds habituel.</p>
    </section>

    <section class="carte">
      <h2>Points Orange Money proches</h2>
      ${donnees.voisins.length ? donnees.voisins.map((v) => `
        <div class="voisin"><span class="pastille ${esc(v.niveau)}"></span><div><b>${esc(v.point_id)}</b> <span class="muet petit">${esc(v.type)} · ${esc(String(v.distance_km).replace('.', ','))} km</span></div>
        <span class="espace"></span><span class="petit">${v.niveau === 'faible' ? 'peut dépanner' : esc(NIVEAUX[v.niveau])}</span></div>`).join('')
        : '<p class="muet">Aucun point à moins de 3 km.</p>'}
      <p class="petit muet" style="margin:8px 0 0">En cas de manque, orientez vos clients ou échangez espèces/UV avec un point voisin peu chargé.</p>
    </section>`;
  corps.querySelectorAll('.jour').forEach((b) => b.addEventListener('click', () => {
    jourSel = Number(b.dataset.i);
    corps.querySelectorAll('.jour').forEach((x) => x.classList.toggle('sel', x === b));
    detailJour();
  }));
  corps.querySelector('#b-solde').onclick = modaleSolde;
  const rapide = corps.querySelector('#b-demande-rapide');
  if (rapide) rapide.onclick = () => modaleDemande({ type: 'especes', montant: p.montant_a_prevoir, date: p.date_rupture });
  detailJour();
  graphe(corps.querySelector('#g-agent-flux'), {
    type: 'bar',
    data: {
      labels: p.jours.map((j) => `${jourCourt(j.date)} ${dateObj(j.date).getDate()}`),
      datasets: [
        { type: 'bar', label: 'Retraits prévus', data: p.jours.map((j) => j.retraits_prevus), backgroundColor: p.jours.map((j) => (j.niveau === 'eleve' ? '#cd3c14' : '#ff7900')), borderRadius: 4, order: 2 },
        { type: 'bar', label: 'Dépôts prévus', data: p.jours.map((j) => j.depots_prevus), backgroundColor: '#c9c9c9', borderRadius: 4, order: 3 },
        { type: 'line', label: 'Espèces le matin', data: p.jours.map((j) => j.especes_debut), borderColor: '#000', backgroundColor: '#000', pointRadius: 3, tension: 0.2, order: 1 },
      ],
    },
    options: { maintainAspectRatio: false, plugins: { legend: { position: 'bottom', labels: { boxWidth: 12 } }, tooltip: { callbacks: { label: (c) => `${c.dataset.label} : ${fcfa(c.raw)}` } } },
      scales: { y: { ...axeFcfa, beginAtZero: true }, x: sansGrille } },
  });
}

function detailJour() {
  const z = racine.querySelector('#detail-jour');
  if (!z) return;
  const j = donnees.projection.jours[jourSel];
  z.innerHTML = `
    <div class="ligne-flex"><b>${esc(jourLongMaj(j.date))}</b><span class="espace"></span>${badgeNiveau(j.niveau)}</div>
    <p style="margin:8px 0">Risque de manquer d’espèces : <b>${esc(pct(j.risque))}</b>. Retraits prévus ${esc(fcfa(j.retraits_prevus))}
      (jusqu’à ${esc(fcfa(j.retraits_prudents))} dans 9 cas sur 10), dépôts ${esc(fcfa(j.depots_prevus))}.</p>
    ${j.raisons.length ? `<div>${j.raisons.map((r) => `<span class="puce">${esc(r)}</span>`).join('')}</div>` : ''}
    ${j.montant_especes > 0 ? `<p style="margin:8px 0 0">À prévoir : <b>${esc(fcfa(j.especes_debut + j.montant_especes))}</b> en caisse le matin (+${esc(fcfa(j.montant_especes))}).</p>` : '<p style="margin:8px 0 0">Votre fonds de départ devrait suffire.</p>'}
    <details style="margin-top:10px"><summary class="gras">Pourquoi ?</summary><div style="margin-top:8px">${effetsHtml(j.effets)}</div></details>`;
}

// ================================================================== calendrier
function vueCalendrier(corps) {
  const cal = donnees.calendrier;
  const premier = dateObj(cal[0].date);
  const decalage = (premier.getDay() + 6) % 7;            // semaine commençant le lundi
  if (calSel == null) calSel = Math.max(0, cal.findIndex((c) => c.niveau === 'eleve'));
  const nbEleve = cal.filter((c) => c.niveau === 'eleve').length;
  corps.innerHTML = `
    <section class="carte">
      <h2>Mes jours à risque · 30 jours</h2>
      <p class="muet" style="margin:0 0 12px">${nbEleve} jour${nbEleve > 1 ? 's' : ''} à risque élevé. Les 7 premiers jours viennent du modèle d’IA (soulignés d’un trait), les suivants de l’historique de votre point et de votre commune (paie, fêtes, marchés).</p>
      <div class="calendrier">
        ${['L', 'M', 'M', 'J', 'V', 'S', 'D'].map((d) => `<div class="tete">${d}</div>`).join('')}
        ${'<div class="cal vide-jour"></div>'.repeat(decalage)}
        ${cal.map((c, i) => `<button class="cal ${esc(c.niveau)} ${c.source === 'modele' ? 'ia' : ''} ${i === calSel ? 'sel' : ''}" data-i="${i}"
            aria-label="${esc(jourLong(c.date))} : ${esc(NIVEAUX[c.niveau])}">${dateObj(c.date).getDate()}<small>${esc(dateCourte(c.date).split(' ')[1])}</small></button>`).join('')}
      </div>
      <div class="legende" style="margin-top:12px"><span><span class="pastille eleve"></span>élevé</span><span><span class="pastille modere"></span>modéré</span><span><span class="pastille faible" style="background:#fff;border:1px solid #ccc"></span>faible</span></div>
      <div class="detail-jour" id="detail-cal"></div>
    </section>
    <section class="carte">
      <h2>Prochains jours difficiles</h2>
      ${cal.filter((c) => c.niveau !== 'faible').slice(0, 8).map((c) => `
        <div class="voisin"><span class="pastille ${esc(c.niveau)}"></span><div><b>${esc(jourLongMaj(c.date))}</b><div class="petit muet">${esc(c.raisons.join(' · ') || 'Demande habituellement forte')}</div></div>
        <span class="espace"></span><span class="petit">${c.source === 'modele' ? esc(pct(c.score)) : 'historique'}</span></div>`).join('') || '<p class="muet">Aucun jour difficile repéré.</p>'}
    </section>`;
  const detail = () => {
    const c = cal[calSel];
    corps.querySelector('#detail-cal').innerHTML = `
      <div class="ligne-flex"><b>${esc(jourLongMaj(c.date))}</b><span class="espace"></span>${badgeNiveau(c.niveau)}</div>
      <p style="margin:6px 0">${c.source === 'modele' ? `Prévision du modèle : ${esc(pct(c.score))} de risque de rupture.` : `Estimation calendaire : ${esc(pct(c.score))} des jours comparables ont connu une rupture à votre point.`}</p>
      ${c.raisons.length ? c.raisons.map((r) => `<span class="puce">${esc(r)}</span>`).join('') : '<span class="muet petit">Pas d’événement particulier.</span>'}
      ${c.montant ? `<p style="margin:8px 0 0">Complément conseillé : <b>${esc(fcfa(c.montant))}</b>.</p>` : ''}`;
  };
  corps.querySelectorAll('.cal[data-i]').forEach((b) => b.addEventListener('click', () => {
    calSel = Number(b.dataset.i);
    corps.querySelectorAll('.cal[data-i]').forEach((x) => x.classList.toggle('sel', x === b));
    detail();
  }));
  detail();
}

// ================================================================== alertes
async function vueAlertes(corps) {
  corps.innerHTML = '<div class="vide"><span class="spinner"></span></div>';
  try {
    const alertes = await api('./api/agent/alertes');
    corps.innerHTML = `<h2 style="font-size:19px">Alertes d’Orange</h2>
      ${alertes.length ? alertes.map((a) => `
        <article class="alerte-item ${esc(a.niveau)} ${a.lu_le ? '' : 'non-lue'}">
          <div class="ligne-flex"><span class="badge ${esc(a.niveau)}">${esc(NIVEAUX_ALERTE[a.niveau])}</span>${a.lu_le ? '' : '<span class="badge neutre">Nouveau</span>'}
            <span class="espace"></span><span class="petit muet">${esc(dateHeure(a.cree_le))}</span></div>
          <h3>${esc(a.titre)}</h3><p>${esc(a.message)}</p>
          ${a.date_concernee ? `<span class="petit muet">Concerne : ${esc(jourLong(a.date_concernee))}</span>` : ''}
        </article>`).join('') : '<div class="carte vide">Aucune alerte pour le moment.</div>'}`;
    const nonLues = alertes.filter((a) => !a.lu_le);
    if (nonLues.length) {
      await Promise.all(nonLues.map((a) => api(`./api/agent/alertes/${a.id}/lue`, { methode: 'POST' })));
      donnees.alertes_non_lues = 0;
      racine.querySelectorAll('.compte').forEach((x) => x.remove());
    }
  } catch (err) { corps.innerHTML = `<div class="vide">${esc(err.message)}</div>`; }
}

// ================================================================== demandes
async function vueDemandes(corps) {
  corps.innerHTML = '<div class="vide"><span class="spinner"></span></div>';
  try {
    const dem = await api('./api/agent/demandes');
    const p = donnees.projection;
    corps.innerHTML = `
      <section class="carte">
        <h2>Demander un réapprovisionnement</h2>
        <p class="muet" style="margin:0 0 12px">Votre demande arrive directement dans la console Orange. Vous serez notifié de sa prise en charge.</p>
        <button class="btn orange large" id="b-nouvelle">${ico('boite', 18)} Nouvelle demande</button>
      </section>
      <h2 style="font-size:17px">Mes demandes</h2>
      ${dem.length ? dem.map((d) => `
        <article class="alerte-item ${d.statut === 'refusee' ? 'urgent' : d.statut === 'livree' ? '' : 'attention'}">
          <div class="ligne-flex"><b>${d.type === 'especes' ? 'Espèces' : 'UV'} · ${esc(fcfa(d.montant))}</b><span class="espace"></span><span class="badge ${esc(d.statut)}">${esc(STATUTS[d.statut])}</span></div>
          <p class="petit muet" style="margin:4px 0">Envoyée le ${esc(dateHeure(d.cree_le))}${d.date_souhaitee ? ` · pour le ${esc(jourLong(d.date_souhaitee))}` : ''}</p>
          ${d.message ? `<p>${esc(d.message)}</p>` : ''}
          ${d.reponse ? `<p><b>Réponse d’Orange :</b> ${esc(d.reponse)}</p>` : ''}
        </article>`).join('') : '<div class="carte vide">Aucune demande envoyée.</div>'}`;
    corps.querySelector('#b-nouvelle').onclick = () => modaleDemande({ type: 'especes', montant: p.montant_a_prevoir || 500000, date: p.date_rupture });
  } catch (err) { corps.innerHTML = `<div class="vide">${esc(err.message)}</div>`; }
}

// ================================================================== modales
function modaleSolde() {
  const s = donnees.solde;
  const b = ouvrirModale(`
    <h2>Mettre à jour mon solde</h2>
    <form id="f-solde">
      <div class="champ"><label for="s-esp">Espèces en caisse (FCFA)</label><input id="s-esp" type="number" min="0" step="1000" inputmode="numeric" required value="${Math.round(s.especes)}"></div>
      <div class="champ"><label for="s-uv">Solde électronique UV (FCFA)</label><input id="s-uv" type="number" min="0" step="1000" inputmode="numeric" required value="${Math.round(s.uv)}">
        <span class="aide">Le solde UV se lit dans votre menu Orange Money marchand.</span></div>
      <div class="actions"><button type="button" class="btn contour" data-fermer>Annuler</button><button class="btn orange" type="submit">Recalculer ma prévision</button></div>
    </form>`);
  b.querySelector('#f-solde').addEventListener('submit', async (e) => {
    e.preventDefault();
    const esp = Number(b.querySelector('#s-esp').value), uv = Number(b.querySelector('#s-uv').value);
    if (!(esp >= 0) || !(uv >= 0)) return toast('Montants invalides.', true);
    try {
      donnees = await api('./api/agent/solde', { methode: 'POST', corps: { especes: esp, uv } });
      jourSel = Math.max(0, donnees.projection.jours.findIndex((j) => j.date === donnees.projection.date_rupture));
      fermerModale(); afficher(); toast('Solde enregistré : prévision mise à jour.');
    } catch (err) { toast(err.message, true); }
  });
}

function modaleDemande({ type, montant, date }) {
  const b = ouvrirModale(`
    <h2>Demande de réapprovisionnement</h2>
    <form id="f-dem">
      <div class="champ"><label for="d-type">Type</label><select id="d-type"><option value="especes" ${type === 'especes' ? 'selected' : ''}>Espèces</option><option value="uv" ${type === 'uv' ? 'selected' : ''}>UV (monnaie électronique)</option></select></div>
      <div class="champ"><label for="d-montant">Montant (FCFA)</label><input id="d-montant" type="number" min="10000" step="10000" required value="${Math.max(10000, Math.round(montant || 0))}"></div>
      <div class="champ"><label for="d-date">Pour le</label><input id="d-date" type="date" value="${esc(date || '')}"></div>
      <div class="champ"><label for="d-msg">Message (facultatif)</label><textarea id="d-msg" rows="3" maxlength="500" placeholder="Ex. : passage avant 8 h si possible"></textarea></div>
      <div class="actions"><button type="button" class="btn contour" data-fermer>Annuler</button><button class="btn orange" type="submit">${ico('envoi', 16)} Envoyer</button></div>
    </form>`);
  b.querySelector('#f-dem').addEventListener('submit', async (e) => {
    e.preventDefault();
    const corps = { type: b.querySelector('#d-type').value, montant: Number(b.querySelector('#d-montant').value),
      date_souhaitee: b.querySelector('#d-date').value || null, message: b.querySelector('#d-msg').value || null };
    if (!(corps.montant > 0)) return toast('Indiquez un montant.', true);
    try {
      await api('./api/agent/demandes', { methode: 'POST', corps });
      fermerModale(); toast('Demande envoyée à Orange.');
      if (onglet() === 'demandes') afficher(); else location.hash = '#/demandes';
    } catch (err) { toast(err.message, true); }
  });
}

export { couleurRisque, fcfaCourt };
