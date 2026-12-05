import Ionicons from '@expo/vector-icons/Ionicons';
import { router } from 'expo-router';
import { Pressable, ScrollView, StyleSheet, Text, View } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';

import { CarteVerdict } from '../../components/Cartes';
import { Entete } from '../../components/Entete';
import { useEtat } from '../../lib/store';
import { C, E, R, verdictStyle } from '../../lib/theme';

export default function Analyses() {
  const e = useEtat();
  const n = (v: keyof typeof verdictStyle) => e.analyses.filter((a) => a.verdict === v).length;
  return (
    <SafeAreaView style={s.ecran} edges={['top']}>
      <ScrollView contentContainerStyle={s.contenu}>
        <Entete titre="Mes analyses" sousTitre="Les projets évalués par le conseiller IA sont gardés ici." />
        {e.analyses.length === 0 ? (
          <View style={s.vide}>
            <Ionicons name="document-text-outline" size={40} color={C.texte3} />
            <Text style={s.videTxt}>Aucune analyse pour l’instant.</Text>
            <Pressable style={s.bouton} onPress={() => router.navigate('/conseiller')}>
              <Text style={s.boutonTxt}>Évaluer un projet</Text>
            </Pressable>
          </View>
        ) : (
          <>
            <View style={s.resume}>
              {(['favorable', 'mitige', 'risque'] as const).map((v) => (
                <View key={v} style={[s.resumeCase, { backgroundColor: verdictStyle[v].fond }]}>
                  <Text style={[s.resumeNb, { color: verdictStyle[v].couleur }]}>{n(v)}</Text>
                  <Text style={s.resumeLib}>{verdictStyle[v].libelle}</Text>
                </View>
              ))}
            </View>
            {e.analyses.map((a) => (
              <View key={a.id}>
                <Text style={s.date}>{new Date(a.date).toLocaleDateString('fr-FR', { day: 'numeric', month: 'long', hour: '2-digit', minute: '2-digit' })}</Text>
                <CarteVerdict c={a} compacte />
              </View>
            ))}
          </>
        )}
      </ScrollView>
    </SafeAreaView>
  );
}

const s = StyleSheet.create({
  ecran: { flex: 1, backgroundColor: C.fond },
  contenu: { paddingHorizontal: E.l, paddingBottom: 40 },
  vide: { alignItems: 'center', gap: E.m, marginTop: 80 },
  videTxt: { color: C.texte2, fontSize: 15 },
  bouton: { backgroundColor: C.orange, borderRadius: R.pill, paddingHorizontal: 20, paddingVertical: 11 },
  boutonTxt: { color: '#000', fontWeight: '700' },
  resume: { flexDirection: 'row', gap: E.m, marginTop: E.l },
  resumeCase: { flex: 1, borderRadius: R.m, padding: E.m, alignItems: 'center' },
  resumeNb: { fontSize: 26, fontWeight: '800' },
  resumeLib: { color: C.texte2, fontSize: 12 },
  date: { color: C.texte3, fontSize: 12, marginTop: E.l },
});
