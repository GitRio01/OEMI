// Client de l'API du conseiller IA (backend FastAPI).
import Constants from 'expo-constants';
import { Platform } from 'react-native';

export type Langue = 'fr' | 'bci' | 'bm';

export const LANGUES: { code: Langue; court: string; nom: string }[] = [
  { code: 'fr', court: 'FR', nom: 'Français' },
  { code: 'bm', court: 'Bambara', nom: 'Bambara' },
  { code: 'bci', court: 'Baoulé', nom: 'Baoulé' },
];
export const nomLangue = (l: Langue) => LANGUES.find((x) => x.code === l)?.nom ?? l;

export type Facteur = { nom: string; score: number; effet: 'positif' | 'negatif' | 'neutre'; explication: string };

export type CarteEvaluation = {
  type: 'evaluation';
  commune: string;
  activite: string;
  activite_libelle: string;
  score: number;
  verdict: 'favorable' | 'mitige' | 'risque';
  verdict_libelle: string;
  facteurs: Facteur[];
  previsions: { jours_forts?: string[]; jour_le_plus_calme?: string; fin_de_mois?: string; tendance?: string };
  conseils: string[];
  hypotheses: string[];
  confiance: string;
  modele: string;
};
export type CarteRecommandation = {
  type: 'recommandation';
  commune: string;
  classement: { activite: string; score: number; verdict: CarteEvaluation['verdict']; raison_principale: string }[];
};
export type CarteFrequentation = {
  type: 'frequentation';
  commune: string;
  prochains_jours: { date: string; jour: string; indice_frequentation: number; fin_de_mois: boolean }[];
  evenements_a_venir: { date: string; evenement: string; statut: string }[];
  effet_fin_de_mois_pct: number;
};
export type Carte = CarteEvaluation | CarteRecommandation | CarteFrequentation;

export type ReponseChat = {
  session_id: string;
  langue: Langue;
  texte: string;
  texte_fr: string;
  transcription?: string | null;
  transcription_fr?: string | null;
  audio_url?: string | null;
  cartes: Carte[];
  avertissements: string[];
  moteur: string;
};

export type Sante = {
  ok: boolean;
  ia: string;
  modele: { nom: string; version: string; provisoire: boolean };
  voix: { stt: Record<string, string>; tts: Record<string, string>; traduction: string | Record<string, string> };
  communes_pilotes: string[];
};

export type Commune = {
  commune: string;
  presence_moyenne_jour: number;
  profils_pct: Record<string, number>;
  iae_evolution_12_mois_pct: number;
};

/** Adresse par défaut : la machine qui sert l'application en développement, port 8000. */
export function urlParDefaut(): string {
  if (Platform.OS === 'web' && typeof window !== 'undefined') return `${window.location.protocol}//${window.location.hostname}:8000`;
  const hote = Constants.expoConfig?.hostUri?.split(':')[0];
  return hote ? `http://${hote}:8000` : 'http://192.168.1.10:8000';
}

async function lire<T>(r: Response): Promise<T> {
  if (!r.ok) {
    let detail = `Erreur ${r.status}`;
    try {
      const j = await r.json();
      if (j?.detail) detail = typeof j.detail === 'string' ? j.detail : JSON.stringify(j.detail);
    } catch {
      /* corps non JSON */
    }
    throw new Error(detail);
  }
  return (await r.json()) as T;
}

function avecDelai(ms: number) {
  const c = new AbortController();
  const t = setTimeout(() => c.abort(), ms);
  return { signal: c.signal, fin: () => clearTimeout(t) };
}

export const api = {
  async sante(base: string): Promise<Sante> {
    const d = avecDelai(8000);
    try {
      return await lire<Sante>(await fetch(`${base}/api/sante`, { signal: d.signal }));
    } finally {
      d.fin();
    }
  },
  async communes(base: string): Promise<Commune[]> {
    return lire<Commune[]>(await fetch(`${base}/api/communes`));
  },
  async chat(base: string, corps: { session_id?: string; message: string; langue: Langue; commune?: string | null; reponse_vocale: boolean }) {
    const d = avecDelai(90000);
    try {
      return await lire<ReponseChat>(
        await fetch(`${base}/api/chat`, {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify(corps),
          signal: d.signal,
        }),
      );
    } finally {
      d.fin();
    }
  },
  async voix(base: string, uri: string, p: { session_id?: string; langue: Langue; commune?: string | null; reponse_vocale: boolean }) {
    const form = new FormData();
    if (Platform.OS === 'web') {
      const blob = await (await fetch(uri)).blob();
      form.append('audio', blob, 'note.webm');
    } else {
      // React Native : un objet { uri, name, type } est envoyé comme fichier
      form.append('audio', { uri, name: 'note.m4a', type: 'audio/m4a' } as unknown as Blob);
    }
    if (p.session_id) form.append('session_id', p.session_id);
    form.append('langue', p.langue);
    if (p.commune) form.append('commune', p.commune);
    form.append('reponse_vocale', String(p.reponse_vocale));
    const d = avecDelai(120000);
    try {
      return await lire<ReponseChat>(await fetch(`${base}/api/voix`, { method: 'POST', body: form, signal: d.signal }));
    } finally {
      d.fin();
    }
  },
  async reinitialiser(base: string, session: string) {
    await fetch(`${base}/api/session/${session}/reinitialiser`, { method: 'POST' }).catch(() => undefined);
  },
};
