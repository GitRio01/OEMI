// Point d'entrée : connexion, puis espace Orange (vue large) ou espace prestataire (mobile).
import { api, esc, ico, toast, detruireGraphes, fermerModale } from './ui.js';
import { demarrerAdmin } from './admin.js';
import { demarrerAgent } from './agent.js';

const app = document.getElementById('app');
export const etat = { utilisateur: null, parametres: null };

async function demarrer() {
  try {
    etat.parametres = await api('./api/parametres');
  } catch {
    app.innerHTML = '<div class="vide">Le service est momentanément indisponible. Réessayez dans quelques instants.</div>';
    return;
  }
  try {
    etat.utilisateur = await api('./api/moi');
  } catch {
    etat.utilisateur = null;
  }
  router();
}

export function router() {
  detruireGraphes();
  fermerModale();
  if (!etat.utilisateur) return ecranConnexion();
  if (etat.utilisateur.role === 'agent') demarrerAgent(app, etat);
  else demarrerAdmin(app, etat);
}

export async function deconnexion() {
  try { await api('./api/deconnexion', { methode: 'POST' }); } catch { /* déjà déconnecté */ }
  etat.utilisateur = null;
  location.hash = '';
  router();
}

window.addEventListener('session-expiree', () => {
  if (etat.utilisateur) { etat.utilisateur = null; toast('Session expirée : reconnectez-vous.', true); router(); }
});

function ecranConnexion(role = 'orange') {
  const demo = etat.parametres.comptes_demo;
  const estOrange = role === 'orange';
  app.innerHTML = `
  <div class="connexion">
    <section class="pan-noir">
      <div>
        <img class="logo" src="./static/img/orange-logo.png" alt="Orange">
        <h1>Liquidity <span>OM</span></h1>
        <p>Anticiper les ruptures de cash du réseau Orange Money, avant qu’elles n’arrivent.</p>
        <ul>
          <li>Prestataires : savoir quand l’argent va manquer et quels jours seront difficiles.</li>
          <li>Orange : voir chaque point par localité, prévoir les ruptures et envoyer des alertes.</li>
          <li>Prévisions calculées par le modèle d’IA entraîné sur nos données (XGBoost).</li>
        </ul>
      </div>
      <p class="petit" style="color:#888">OEMI · Orange Think Tank Challenge 2026 · Prototype sur données simulées</p>
    </section>
    <section class="pan-form">
      <form id="f-connexion" autocomplete="on" novalidate>
        <div class="onglets-role" role="tablist">
          <button type="button" role="tab" data-role="orange" class="${estOrange ? 'actif' : ''}" aria-selected="${estOrange}">Équipe Orange</button>
          <button type="button" role="tab" data-role="agent" class="${estOrange ? '' : 'actif'}" aria-selected="${!estOrange}">Prestataire OM</button>
        </div>
        <h2>${estOrange ? 'Connexion à la console réseau' : 'Connexion à mon point Orange Money'}</h2>
        <div id="erreur-cnx"></div>
        <div class="champ">
          <label for="ident">${estOrange ? 'Identifiant' : 'Numéro de point'}</label>
          <input id="ident" name="username" required autocomplete="username" placeholder="${estOrange ? 'prenom.nom' : 'OM-ABJ-003'}" autocapitalize="off">
        </div>
        <div class="champ">
          <label for="mdp">${estOrange ? 'Mot de passe' : 'Code PIN'}</label>
          <input id="mdp" name="password" type="password" required autocomplete="current-password" ${estOrange ? '' : 'inputmode="numeric"'}>
        </div>
        <button class="btn orange large" type="submit" id="b-cnx">Se connecter</button>
        ${demo ? `<div class="comptes-demo"><b>Comptes de démonstration</b> (cliquer pour remplir)
          ${estOrange ? demo.orange.map((c) => `<button type="button" data-i="${esc(c.identifiant)}" data-m="${esc(c.mot_de_passe)}">${esc(c.identifiant)} · ${esc(c.role)}</button>`).join('')
                      : `<button type="button" data-i="OM-ABJ-003" data-m="${esc(demo.prestataire.mot_de_passe)}">OM-ABJ-003 · Port-Bouët, point de marché</button>
                         <button type="button" data-i="OM-ABJ-150" data-m="${esc(demo.prestataire.mot_de_passe)}">OM-ABJ-150 · autre point</button>
                         <span class="muet">PIN commun de démonstration : ${esc(demo.prestataire.mot_de_passe)}</span>`}
        </div>` : ''}
      </form>
    </section>
  </div>`;
  app.querySelectorAll('[data-role]').forEach((b) => b.addEventListener('click', () => ecranConnexion(b.dataset.role)));
  app.querySelectorAll('.comptes-demo [data-i]').forEach((b) => b.addEventListener('click', () => {
    app.querySelector('#ident').value = b.dataset.i; app.querySelector('#mdp').value = b.dataset.m;
  }));
  app.querySelector('#f-connexion').addEventListener('submit', async (e) => {
    e.preventDefault();
    const ident = app.querySelector('#ident').value.trim();
    const mdp = app.querySelector('#mdp').value;
    const zone = app.querySelector('#erreur-cnx');
    if (!ident || !mdp) { zone.innerHTML = '<div class="message-erreur">Renseignez les deux champs.</div>'; return; }
    const b = app.querySelector('#b-cnx');
    b.disabled = true; b.innerHTML = '<span class="spinner mini"></span> Connexion…';
    try {
      etat.utilisateur = await api('./api/connexion', { methode: 'POST', corps: { identifiant: ident, mot_de_passe: mdp } });
      location.hash = '';
      router();
    } catch (err) {
      zone.innerHTML = `<div class="message-erreur">${esc(err.message)}</div>`;
      b.disabled = false; b.textContent = 'Se connecter';
    }
  });
}

export { ico };
demarrer();
