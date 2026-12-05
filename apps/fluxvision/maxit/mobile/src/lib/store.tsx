// État global de l'application, persisté sur le téléphone (AsyncStorage).
import AsyncStorage from '@react-native-async-storage/async-storage';
import React, { createContext, useCallback, useContext, useEffect, useMemo, useState } from 'react';

import { CarteEvaluation, Carte, Langue, urlParDefaut } from './api';

export type Message = {
  id: string;
  lireAuto?: boolean; // lecture automatique de la réponse vocale (non persisté)
  auteur: 'moi' | 'ia' | 'systeme';
  texte: string;
  texteFr?: string;
  audio?: string | null; // URL distante (réponse IA) ou URI locale (note vocale envoyée)
  dureeMs?: number;
  cartes?: Carte[];
  avertissements?: string[];
  date: number;
};

export type Analyse = CarteEvaluation & { id: string; date: number };

type Etat = {
  pret: boolean;
  serveur: string;
  langue: Langue;
  reponseVocale: boolean;
  commune: string | null;
  sessionId: string;
  messages: Message[];
  analyses: Analyse[];
  brouillon: string | null; // message proposé depuis l'accueil
};

type Actions = {
  maj: (p: Partial<Etat>) => void;
  ajouterMessage: (m: Message) => void;
  remplacerMessage: (id: string, m: Partial<Message>) => void;
  ajouterAnalyse: (c: CarteEvaluation) => void;
  nouvelleConversation: () => void;
  effacerTout: () => Promise<void>;
};

const CLE = 'maxit-conseiller:v1';
const nouvelId = () => Math.random().toString(36).slice(2) + Date.now().toString(36);

const Ctx = createContext<(Etat & Actions) | null>(null);

export function FournisseurEtat({ children }: { children: React.ReactNode }) {
  const [e, setE] = useState<Etat>({
    pret: false,
    serveur: urlParDefaut(),
    langue: 'fr',
    reponseVocale: false,
    commune: null,
    sessionId: nouvelId(),
    messages: [],
    analyses: [],
    brouillon: null,
  });

  useEffect(() => {
    AsyncStorage.getItem(CLE)
      .then((s) => {
        const sauve = s ? JSON.parse(s) : {};
        setE((x) => ({ ...x, ...sauve, brouillon: null, pret: true }));
      })
      .catch(() => setE((x) => ({ ...x, pret: true })));
  }, []);

  useEffect(() => {
    if (!e.pret) return;
    const { pret, brouillon, ...aSauver } = e;
    aSauver.messages = aSauver.messages.slice(-80).map((m) => ({ ...m, lireAuto: false }));
    AsyncStorage.setItem(CLE, JSON.stringify(aSauver)).catch(() => undefined);
  }, [e]);

  const maj = useCallback((p: Partial<Etat>) => setE((x) => ({ ...x, ...p })), []);
  const ajouterMessage = useCallback((m: Message) => setE((x) => ({ ...x, messages: [...x.messages, m] })), []);
  const remplacerMessage = useCallback(
    (id: string, m: Partial<Message>) => setE((x) => ({ ...x, messages: x.messages.map((y) => (y.id === id ? { ...y, ...m } : y)) })),
    [],
  );
  const ajouterAnalyse = useCallback(
    (c: CarteEvaluation) =>
      setE((x) => ({
        ...x,
        analyses: [{ ...c, id: nouvelId(), date: Date.now() }, ...x.analyses.filter((a) => !(a.commune === c.commune && a.activite === c.activite))].slice(0, 30),
      })),
    [],
  );
  const nouvelleConversation = useCallback(() => setE((x) => ({ ...x, messages: [], sessionId: nouvelId() })), []);
  const effacerTout = useCallback(async () => {
    await AsyncStorage.removeItem(CLE);
    setE((x) => ({ ...x, messages: [], analyses: [], commune: null, sessionId: nouvelId() }));
  }, []);

  const valeur = useMemo(
    () => ({ ...e, maj, ajouterMessage, remplacerMessage, ajouterAnalyse, nouvelleConversation, effacerTout }),
    [e, maj, ajouterMessage, remplacerMessage, ajouterAnalyse, nouvelleConversation, effacerTout],
  );
  return <Ctx.Provider value={valeur}>{children}</Ctx.Provider>;
}

export function useEtat() {
  const v = useContext(Ctx);
  if (!v) throw new Error('useEtat doit être utilisé dans <FournisseurEtat>');
  return v;
}

/** Crée un message horodaté (hors rendu, pour rester pur). */
export function creerMessage(p: Omit<Message, 'id' | 'date'>): Message {
  return { id: nouvelId(), date: Date.now(), ...p };
}

export { nouvelId };
