import Ionicons from '@expo/vector-icons/Ionicons';
import { useState } from 'react';
import { ActivityIndicator, Alert, Platform, Pressable, ScrollView, StyleSheet, Switch, Text, TextInput, View } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';

import { Entete } from '../../components/Entete';
import { api, LANGUES, Sante } from '../../lib/api';
import { useEtat } from '../../lib/store';
import { C, E, R } from '../../lib/theme';

const NOMS: Record<string, string> = {
  whisper_api: 'Whisper (API)', faster_whisper: 'Whisper (local)', edge_tts: 'Edge (neuronale)', http: 'Service externe',
  mms: 'MMS (local)', deepseek: 'DeepSeek', simulation: 'Simulation', aucun: 'Non configuré',
  nemo_local: 'RobotsMali (local)', whisper_local: 'Whisper (local)', nllb_local: 'NLLB (local)', maliba: 'MALIBA-AI (local)',
};

export default function Reglages() {
  const e = useEtat();
  const [url, setUrl] = useState(e.serveur);
  const [test, setTest] = useState<{ ok: boolean; sante?: Sante; erreur?: string } | null>(null);
  const [enCours, setEnCours] = useState(false);

  const tester = async () => {
    const u = url.trim().replace(/\/+$/, '');
    e.maj({ serveur: u });
    setEnCours(true);
    try {
      setTest({ ok: true, sante: await api.sante(u) });
    } catch (err) {
      setTest({ ok: false, erreur: err instanceof Error ? err.message : String(err) });
    } finally {
      setEnCours(false);
    }
  };

  const effacer = () => {
    const faire = () => e.effacerTout();
    if (Platform.OS === 'web') faire();
    else Alert.alert('Effacer', 'Effacer la conversation et les analyses enregistrées sur ce téléphone ?', [
      { text: 'Annuler', style: 'cancel' },
      { text: 'Effacer', style: 'destructive', onPress: faire },
    ]);
  };

  const v = test?.sante?.voix;
  return (
    <SafeAreaView style={s.ecran} edges={['top']}>
      <ScrollView contentContainerStyle={s.contenu} keyboardShouldPersistTaps="handled">
        <Entete titre="Réglages" />

        <Text style={s.section}>Serveur du conseiller IA</Text>
        <View style={s.carte}>
          <Text style={s.label}>Adresse de l’API</Text>
          <TextInput value={url} onChangeText={setUrl} autoCapitalize="none" autoCorrect={false} keyboardType="url" style={s.champ}
            placeholder="http://192.168.1.10:8000" placeholderTextColor={C.texte3} />
          <Pressable style={s.bouton} onPress={tester} disabled={enCours}>
            {enCours ? <ActivityIndicator color="#000" /> : <Text style={s.boutonTxt}>Enregistrer et tester</Text>}
          </Pressable>
          {test ? (
            test.ok && test.sante ? (
              <View style={{ marginTop: E.m, gap: 6 }}>
                <Ligne icone="checkmark-circle" coul={C.vert} txt="Connecté" />
                <Ligne icone="sparkles" coul={C.orange} txt={`IA : ${test.sante.ia}`} />
                <Ligne icone="analytics" coul={C.orange}
                  txt={`Modèle : ${test.sante.modele.provisoire ? 'provisoire (en attendant le modèle de l’équipe)' : test.sante.modele.nom}`} />
                {v ? (
                  <>
                    {LANGUES.map(({ code, nom }) => {
                      const trad = typeof v.traduction === 'string' ? v.traduction : v.traduction[code];
                      const n = (x?: string) => (x ? NOMS[x] ?? x : '—');
                      return (
                        <Ligne key={code} icone={code === 'fr' ? 'mic' : 'language'} coul={C.orange}
                          txt={`${nom} : écoute ${n(v.stt[code])} · voix ${n(v.tts[code])}${code !== 'fr' ? ` · traduction ${n(trad)}` : ''}`} />
                      );
                    })}
                  </>
                ) : null}
              </View>
            ) : (
              <View style={{ marginTop: E.m }}>
                <Ligne icone="close-circle" coul={C.rouge} txt={`Échec : ${test.erreur}`} />
                <Text style={s.aide}>Le téléphone et l’ordinateur qui fait tourner le serveur doivent être sur le même Wi-Fi. Utilisez l’adresse IP de l’ordinateur (commande ipconfig), port 8000.</Text>
              </View>
            )
          ) : null}
        </View>

        <Text style={s.section}>Conversation</Text>
        <View style={s.carte}>
          <View style={s.ligneReglage}>
            <View style={{ flex: 1 }}>
              <Text style={s.label}>Réponses vocales</Text>
              <Text style={s.aide}>Akissi répond aussi par note vocale à vos messages écrits.</Text>
            </View>
            <Switch value={e.reponseVocale} onValueChange={(x) => e.maj({ reponseVocale: x })} trackColor={{ true: C.orange, false: C.carte2 }} thumbColor="#fff" />
          </View>
          <View style={[s.ligneReglage, { marginTop: E.l }]}>
            <View style={{ flex: 1 }}>
              <Text style={s.label}>Langue</Text>
              <Text style={s.aide}>Langue des notes vocales et des réponses.</Text>
            </View>
            <View style={s.langues}>
              {LANGUES.map(({ code: l, nom }) => (
                <Pressable key={l} onPress={() => e.maj({ langue: l })} style={[s.langue, e.langue === l && s.langueActive]}>
                  <Text style={[s.langueTxt, e.langue === l && { color: '#000' }]}>{nom}</Text>
                </Pressable>
              ))}
            </View>
          </View>
          <Pressable style={[s.bouton, s.boutonSecondaire]} onPress={effacer}>
            <Text style={[s.boutonTxt, { color: C.rouge }]}>Effacer l’historique</Text>
          </Pressable>
        </View>

        <Text style={s.section}>À propos</Text>
        <View style={s.carte}>
          <Text style={s.aPropos}>
            Prototype réalisé pour l’Orange Think Tank Challenge 2026 (projet Flux Vision Adapté). Les avis du conseiller reposent sur des données simulées
            et sur un modèle provisoire : ce sont des aides à la décision, pas des garanties.{'\n\n'}
            Vos notes vocales servent uniquement à la transcription et ne sont pas conservées sur le serveur. Ne communiquez jamais votre code secret
            Orange Money.
          </Text>
        </View>
      </ScrollView>
    </SafeAreaView>
  );
}

function Ligne({ icone, coul, txt }: { icone: React.ComponentProps<typeof Ionicons>['name']; coul: string; txt: string }) {
  return (
    <View style={{ flexDirection: 'row', gap: 8, alignItems: 'flex-start' }}>
      <Ionicons name={icone} size={16} color={coul} style={{ marginTop: 1 }} />
      <Text style={{ color: C.texte2, fontSize: 13, flex: 1, lineHeight: 18 }}>{txt}</Text>
    </View>
  );
}

const s = StyleSheet.create({
  ecran: { flex: 1, backgroundColor: C.fond },
  contenu: { paddingHorizontal: E.l, paddingBottom: 40 },
  section: { color: C.texte, fontSize: 17, fontWeight: '700', marginTop: E.xl, marginBottom: E.s },
  carte: { backgroundColor: C.carte, borderRadius: R.m, padding: E.l, borderWidth: 1, borderColor: C.bord },
  label: { color: C.texte, fontSize: 15, fontWeight: '600' },
  aide: { color: C.texte3, fontSize: 12.5, marginTop: 3, lineHeight: 17 },
  champ: { backgroundColor: C.carte2, color: C.texte, borderRadius: R.s, paddingHorizontal: 14, paddingVertical: 11, marginTop: E.s, fontSize: 15 },
  bouton: { backgroundColor: C.orange, borderRadius: R.pill, paddingVertical: 12, alignItems: 'center', marginTop: E.m },
  boutonSecondaire: { backgroundColor: C.rougeSombre, marginTop: E.xl },
  boutonTxt: { color: '#000', fontWeight: '700', fontSize: 14 },
  ligneReglage: { flexDirection: 'row', alignItems: 'center', gap: E.m },
  langues: { flexDirection: 'row', backgroundColor: C.carte2, borderRadius: R.pill, padding: 3 },
  langue: { paddingHorizontal: 12, paddingVertical: 6, borderRadius: R.pill },
  langueActive: { backgroundColor: C.orange },
  langueTxt: { color: C.texte2, fontSize: 12, fontWeight: '700' },
  aPropos: { color: C.texte2, fontSize: 13, lineHeight: 19 },
});
