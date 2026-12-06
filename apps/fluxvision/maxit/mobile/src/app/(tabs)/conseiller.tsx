import Ionicons from '@expo/vector-icons/Ionicons';
import {
  RecordingPresets,
  requestRecordingPermissionsAsync,
  setAudioModeAsync,
  useAudioRecorder,
  useAudioRecorderState,
} from 'expo-audio';
import * as Haptics from 'expo-haptics';
import { Image } from 'expo-image';
import React, { useEffect, useRef, useState } from 'react';
import {
  ActivityIndicator,
  Alert,
  KeyboardAvoidingView,
  Platform,
  Pressable,
  ScrollView,
  StyleSheet,
  Text,
  TextInput,
  View,
} from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';

import { CarteResultat } from '../../components/Cartes';
import { LecteurAudio } from '../../components/LecteurAudio';
import { api, Langue, LANGUES, nomLangue, ReponseChat } from '../../lib/api';
import { creerMessage, Message, useEtat } from '../../lib/store';
import { C, E, R } from '../../lib/theme';

const logo = require('../../../assets/images/orange-logo.png');
const COMMUNES = ['Cocody', 'Marcory', 'Plateau'];
const SUGGESTIONS = [
  'Quelle activité lancer à Marcory ?',
  'Un maquis au Plateau avec 2 millions, ça peut marcher ?',
  'Quels sont les meilleurs jours pour vendre à Cocody ?',
];
const fmt = (ms: number) => `${Math.floor(ms / 60000)}:${String(Math.floor((ms / 1000) % 60)).padStart(2, '0')}`;

export default function Conseiller() {
  const e = useEtat();
  const [texte, setTexte] = useState('');
  const [attente, setAttente] = useState(false);
  const defil = useRef<React.ComponentRef<typeof ScrollView>>(null);
  const recorder = useAudioRecorder(RecordingPresets.HIGH_QUALITY);
  const rec = useAudioRecorderState(recorder);

  // message proposé depuis l'accueil
  useEffect(() => {
    if (e.brouillon) {
      // eslint-disable-next-line react-hooks/set-state-in-effect -- synchronise le brouillon venu de l'accueil
      setTexte(e.brouillon);
      e.maj({ brouillon: null });
    }
  }, [e.brouillon]); // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => {
    setTimeout(() => defil.current?.scrollToEnd({ animated: true }), 80);
  }, [e.messages.length, attente]);

  const absolu = (url?: string | null) => (url ? (url.startsWith('http') ? url : `${e.serveur}${url}`) : null);

  const recevoir = (r: ReponseChat) => {
    e.ajouterMessage(creerMessage({
      auteur: 'ia',
      lireAuto: !!r.audio_url,
      texte: r.texte,
      texteFr: r.langue !== 'fr' ? r.texte_fr : undefined,
      audio: absolu(r.audio_url),
      cartes: r.cartes,
      avertissements: r.avertissements,
    }));
    r.cartes.forEach((c) => c.type === 'evaluation' && e.ajouterAnalyse(c));
    if (r.session_id !== e.sessionId) e.maj({ sessionId: r.session_id });
  };

  const erreur = (err: unknown) => {
    const msg = err instanceof Error ? err.message : String(err);
    e.ajouterMessage(creerMessage({
      auteur: 'systeme',
      texte: msg.includes('Network') || msg.includes('fetch') || msg.includes('abort')
        ? `Impossible de joindre le serveur (${e.serveur}). Vérifiez l'adresse dans Réglages et que le téléphone est sur le même Wi-Fi.`
        : msg,
    }));
  };

  const envoyer = async (contenu?: string) => {
    const t = (contenu ?? texte).trim();
    if (!t || attente) return;
    setTexte('');
    e.ajouterMessage(creerMessage({ auteur: 'moi', texte: t }));
    setAttente(true);
    try {
      recevoir(await api.chat(e.serveur, { session_id: e.sessionId, message: t, langue: e.langue, commune: e.commune, reponse_vocale: e.reponseVocale }));
    } catch (err) {
      erreur(err);
    } finally {
      setAttente(false);
    }
  };

  const demarrerEnregistrement = async () => {
    const { granted } = await requestRecordingPermissionsAsync();
    if (!granted) {
      Alert.alert('Micro', "Autorisez l'accès au micro pour envoyer des notes vocales.");
      return;
    }
    await setAudioModeAsync({ allowsRecording: true, playsInSilentMode: true });
    await recorder.prepareToRecordAsync();
    recorder.record();
    Haptics.impactAsync(Haptics.ImpactFeedbackStyle.Medium).catch(() => undefined);
  };

  const arreterEnregistrement = async (envoyerNote: boolean) => {
    const duree = rec.durationMillis;
    await recorder.stop();
    await setAudioModeAsync({ allowsRecording: false, playsInSilentMode: true });
    const uri = recorder.uri;
    if (!envoyerNote || !uri) return;
    if (duree < 700) {
      Alert.alert('Note trop courte', 'Maintenez la parole un peu plus longtemps.');
      return;
    }
    const note = creerMessage({ auteur: 'moi', texte: '', audio: uri, dureeMs: duree });
    const id = note.id;
    e.ajouterMessage(note);
    setAttente(true);
    try {
      const r = await api.voix(e.serveur, uri, { session_id: e.sessionId, langue: e.langue, commune: e.commune, reponse_vocale: true });
      e.remplacerMessage(id, { texte: r.transcription ?? '', texteFr: r.langue !== 'fr' ? r.transcription_fr ?? undefined : undefined });
      recevoir(r);
    } catch (err) {
      erreur(err);
    } finally {
      setAttente(false);
    }
  };

  const nouvelle = () => {
    api.reinitialiser(e.serveur, e.sessionId);
    e.nouvelleConversation();
  };

  const choisirLangue = (l: Langue) => e.maj({ langue: l });

  return (
    <SafeAreaView style={s.ecran} edges={['top']}>
      <View style={s.barre}>
        <Image source={logo} style={s.logo} />
        <View style={{ flex: 1 }}>
          <Text style={s.nom}>Akissi · Conseiller IA</Text>
          <Text style={s.statut}>{attente ? 'en train de répondre…' : 'Commerce et activités · prototype'}</Text>
        </View>
        <Pressable onPress={() => e.maj({ reponseVocale: !e.reponseVocale })} hitSlop={8} accessibilityLabel="Réponses vocales">
          <Ionicons name={e.reponseVocale ? 'volume-high' : 'volume-mute'} size={23} color={e.reponseVocale ? C.orange : C.texte2} />
        </Pressable>
        <Pressable onPress={nouvelle} hitSlop={8} accessibilityLabel="Nouvelle conversation">
          <Ionicons name="create-outline" size={23} color={C.texte} />
        </Pressable>
      </View>

      <View style={s.filtres}>
        <ScrollView horizontal showsHorizontalScrollIndicator={false} contentContainerStyle={{ gap: 6, paddingRight: 6 }}>
          {COMMUNES.map((c) => (
            <Pressable key={c} onPress={() => e.maj({ commune: e.commune === c ? null : c })} style={[s.puce, e.commune === c && s.puceActive]}>
              <Text style={[s.puceTxt, e.commune === c && { color: '#000' }]}>{c}</Text>
            </Pressable>
          ))}
        </ScrollView>
        <View style={s.langues}>
          {LANGUES.map(({ code: l, court }) => (
            <Pressable key={l} onPress={() => choisirLangue(l)} style={[s.langue, e.langue === l && s.langueActive]}>
              <Text style={[s.langueTxt, e.langue === l && { color: '#000' }]}>{court}</Text>
            </Pressable>
          ))}
        </View>
      </View>

      <KeyboardAvoidingView style={{ flex: 1 }} behavior={Platform.OS === 'ios' ? 'padding' : undefined} keyboardVerticalOffset={0}>
        <ScrollView ref={defil} style={{ flex: 1 }} contentContainerStyle={s.fil}>
          {e.messages.length === 0 ? (
            <View style={s.accueil}>
              <View style={s.accueilIcone}>
                <Ionicons name="storefront" size={34} color={C.orange} />
              </View>
              <Text style={s.accueilTitre}>Akwaba ! Je suis Akissi.</Text>
              <Text style={s.accueilTxt}>
                Dites-moi quelle activité vous voulez lancer et dans quelle commune ({COMMUNES.join(', ')}). Je vous dirai si elle a de bonnes
                chances de marcher, et pourquoi. Vous pouvez écrire ou envoyer une note vocale.
              </Text>
              {SUGGESTIONS.map((x) => (
                <Pressable key={x} style={s.suggestion} onPress={() => envoyer(x)}>
                  <Text style={s.suggestionTxt}>{x}</Text>
                  <Ionicons name="arrow-forward" size={16} color={C.orange} />
                </Pressable>
              ))}
            </View>
          ) : null}
          {e.messages.map((m) => (
            <Bulle key={m.id} m={m} />
          ))}
          {attente ? (
            <View style={[s.bulle, s.bulleIA, { flexDirection: 'row', gap: 8, alignItems: 'center' }]}>
              <ActivityIndicator color={C.orange} size="small" />
              <Text style={s.texteIA}>Akissi analyse votre projet…</Text>
            </View>
          ) : null}
        </ScrollView>

        {rec.isRecording ? (
          <View style={s.saisie}>
            <Pressable onPress={() => arreterEnregistrement(false)} style={s.rond} accessibilityLabel="Annuler la note vocale">
              <Ionicons name="trash-outline" size={22} color={C.rouge} />
            </Pressable>
            <View style={s.enregistrement}>
              <View style={s.point} />
              <Text style={s.enregistrementTxt}>
                {fmt(rec.durationMillis)} · en {nomLangue(e.langue).toLowerCase()}
              </Text>
            </View>
            <Pressable onPress={() => arreterEnregistrement(true)} style={[s.rond, s.rondOrange]} accessibilityLabel="Envoyer la note vocale">
              <Ionicons name="send" size={20} color="#000" />
            </Pressable>
          </View>
        ) : (
          <View style={s.saisie}>
            <TextInput
              value={texte}
              onChangeText={setTexte}
              placeholder={e.langue === 'fr' ? 'Écrivez votre message…' : `Écrivez (${nomLangue(e.langue).toLowerCase()})…`}
              placeholderTextColor={C.texte3}
              style={s.champ}
              multiline
              maxLength={1000}
              onSubmitEditing={() => envoyer()}
            />
            {texte.trim() ? (
              <Pressable onPress={() => envoyer()} style={[s.rond, s.rondOrange]} disabled={attente} accessibilityLabel="Envoyer">
                <Ionicons name="send" size={20} color="#000" />
              </Pressable>
            ) : (
              <Pressable onPress={demarrerEnregistrement} style={[s.rond, s.rondOrange]} disabled={attente} accessibilityLabel="Enregistrer une note vocale">
                <Ionicons name="mic" size={22} color="#000" />
              </Pressable>
            )}
          </View>
        )}
      </KeyboardAvoidingView>
    </SafeAreaView>
  );
}

function Bulle({ m }: { m: Message }) {
  const [trad, setTrad] = useState(false);
  if (m.auteur === 'systeme') {
    return (
      <View style={s.systeme}>
        <Ionicons name="warning-outline" size={16} color={C.jaune} />
        <Text style={s.systemeTxt}>{m.texte}</Text>
      </View>
    );
  }
  const moi = m.auteur === 'moi';
  return (
    <View style={{ alignItems: moi ? 'flex-end' : 'flex-start' }}>
      <View style={[s.bulle, moi ? s.bulleMoi : s.bulleIA]}>
        {m.audio ? <LecteurAudio uri={m.audio} clair={moi} autoPlay={!moi && !!m.lireAuto} /> : null}
        {m.texte ? (
          <Text style={[moi ? s.texteMoi : s.texteIA, m.audio ? { marginTop: 8, fontSize: 13.5, opacity: 0.9 } : null]}>
            {m.audio && moi ? '« ' : ''}
            {trad && m.texteFr ? m.texteFr : m.texte}
            {m.audio && moi ? ' »' : ''}
          </Text>
        ) : m.audio && moi ? (
          <Text style={[s.texteMoi, { marginTop: 6, fontSize: 12, opacity: 0.8 }]}>Transcription en cours…</Text>
        ) : null}
        {m.texteFr ? (
          <Pressable onPress={() => setTrad(!trad)}>
            <Text style={[s.traduire, moi && { color: '#000' }]}>{trad ? 'Voir l’original' : 'Voir en français'}</Text>
          </Pressable>
        ) : null}
        <Text style={[s.heure, moi && { color: 'rgba(0,0,0,0.55)' }]}>
          {new Date(m.date).toLocaleTimeString('fr-FR', { hour: '2-digit', minute: '2-digit' })}
        </Text>
      </View>
      {m.cartes?.map((c, i) => (
        <View key={i} style={{ width: '92%' }}>
          <CarteResultat carte={c} />
        </View>
      ))}
      {m.avertissements?.map((a) => (
        <View key={a} style={s.systeme}>
          <Ionicons name="information-circle-outline" size={15} color={C.texte3} />
          <Text style={[s.systemeTxt, { color: C.texte3 }]}>{a}</Text>
        </View>
      ))}
    </View>
  );
}

const s = StyleSheet.create({
  ecran: { flex: 1, backgroundColor: C.fond },
  barre: { flexDirection: 'row', alignItems: 'center', gap: 14, paddingHorizontal: E.l, paddingVertical: E.s },
  logo: { width: 34, height: 34, borderRadius: 4 },
  nom: { color: C.texte, fontSize: 16, fontWeight: '700' },
  statut: { color: C.texte3, fontSize: 12 },
  filtres: { flexDirection: 'row', alignItems: 'center', paddingLeft: E.l, paddingRight: E.l, paddingBottom: E.s, gap: 8, borderBottomWidth: 1, borderBottomColor: C.carte },
  puce: { flexDirection: 'row', alignItems: 'center', gap: 4, borderRadius: R.pill, borderWidth: 1, borderColor: C.bord, paddingHorizontal: 11, paddingVertical: 6, backgroundColor: C.carte },
  puceActive: { backgroundColor: C.orange, borderColor: C.orange },
  puceTxt: { color: C.texte2, fontSize: 13, fontWeight: '600' },
  langues: { flexDirection: 'row', backgroundColor: C.carte, borderRadius: R.pill, padding: 3 },
  langue: { paddingHorizontal: 8, paddingVertical: 5, borderRadius: R.pill },
  langueActive: { backgroundColor: C.orange },
  langueTxt: { color: C.texte2, fontSize: 12, fontWeight: '700' },
  fil: { padding: E.l, gap: E.m, paddingBottom: E.xl },
  accueil: { alignItems: 'center', paddingVertical: E.xl, gap: E.m },
  accueilIcone: { width: 68, height: 68, borderRadius: 20, backgroundColor: C.orangeSombre, alignItems: 'center', justifyContent: 'center' },
  accueilTitre: { color: C.texte, fontSize: 20, fontWeight: '700' },
  accueilTxt: { color: C.texte2, fontSize: 14, textAlign: 'center', lineHeight: 20, marginBottom: E.s },
  suggestion: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', gap: 8, width: '100%', backgroundColor: C.carte, borderRadius: R.m, paddingHorizontal: E.l, paddingVertical: 13, borderWidth: 1, borderColor: C.bord },
  suggestionTxt: { color: C.texte, fontSize: 14, flex: 1 },
  bulle: { maxWidth: '86%', borderRadius: 18, paddingHorizontal: 14, paddingVertical: 10 },
  bulleMoi: { backgroundColor: C.bulleMoi, borderBottomRightRadius: 4 },
  bulleIA: { backgroundColor: C.bulleIA, borderBottomLeftRadius: 4, borderWidth: 1, borderColor: C.bord },
  texteMoi: { color: '#000', fontSize: 15, lineHeight: 21 },
  texteIA: { color: C.texte, fontSize: 15, lineHeight: 21 },
  traduire: { color: C.orange, fontSize: 12, fontWeight: '600', marginTop: 6 },
  heure: { color: C.texte3, fontSize: 10, alignSelf: 'flex-end', marginTop: 4 },
  systeme: { flexDirection: 'row', gap: 6, alignItems: 'flex-start', paddingHorizontal: 4, marginTop: 6, maxWidth: '92%' },
  systemeTxt: { color: C.jaune, fontSize: 12.5, flex: 1, lineHeight: 17 },
  saisie: { flexDirection: 'row', alignItems: 'flex-end', gap: 10, paddingHorizontal: E.m, paddingVertical: E.s, borderTopWidth: 1, borderTopColor: C.carte, backgroundColor: C.fond },
  champ: { flex: 1, minHeight: 46, maxHeight: 120, backgroundColor: C.carte, borderRadius: 23, paddingHorizontal: 18, paddingTop: 13, paddingBottom: 12, color: C.texte, fontSize: 15 },
  rond: { width: 46, height: 46, borderRadius: 23, alignItems: 'center', justifyContent: 'center', backgroundColor: C.carte },
  rondOrange: { backgroundColor: C.orange },
  enregistrement: { flex: 1, height: 46, borderRadius: 23, backgroundColor: C.carte, flexDirection: 'row', alignItems: 'center', gap: 10, paddingHorizontal: 18 },
  point: { width: 10, height: 10, borderRadius: 5, backgroundColor: C.rouge },
  enregistrementTxt: { color: C.texte, fontSize: 15, fontVariant: ['tabular-nums'] },
});
