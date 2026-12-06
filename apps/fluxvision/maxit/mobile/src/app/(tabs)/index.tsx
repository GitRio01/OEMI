import Ionicons from '@expo/vector-icons/Ionicons';
import { router } from 'expo-router';
import { useEffect, useState } from 'react';
import { Pressable, ScrollView, StyleSheet, Text, View } from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';

import { Entete } from '../../components/Entete';
import { api, Commune } from '../../lib/api';
import { useEtat } from '../../lib/store';
import { C, E, R } from '../../lib/theme';

const COMMUNES_SECOURS: Commune[] = [
  { commune: 'Cocody', presence_moyenne_jour: 708352, profils_pct: { residents: 67, navetteurs: 27, visiteurs: 6 }, iae_evolution_12_mois_pct: 6.9 },
  { commune: 'Marcory', presence_moyenne_jour: 262600, profils_pct: { residents: 64, navetteurs: 30, visiteurs: 7 }, iae_evolution_12_mois_pct: 10.7 },
  { commune: 'Plateau', presence_moyenne_jour: 170433, profils_pct: { residents: 6, navetteurs: 77, visiteurs: 17 }, iae_evolution_12_mois_pct: 10.6 },
];

type Nom = React.ComponentProps<typeof Ionicons>['name'];
const SERVICES: { icone: Nom; titre: string; message: string }[] = [
  { icone: 'analytics', titre: 'Évaluer mon projet', message: 'Je veux savoir si mon activité peut marcher.' },
  { icone: 'bulb', titre: "Idées d'activité", message: 'Quelle activité me conseillez-vous de lancer ?' },
  { icone: 'calendar', titre: 'Meilleurs jours', message: 'Quels sont les jours où il y a le plus de monde ?' },
  { icone: 'mic', titre: 'Note vocale', message: '' },
];

const profilDominant = (p: Record<string, number>) => {
  const [k] = Object.entries(p).sort((a, b) => b[1] - a[1])[0];
  return { residents: 'Surtout des résidents', navetteurs: 'Surtout des travailleurs', visiteurs: 'Surtout des visiteurs' }[k] ?? '';
};

export default function Accueil() {
  const e = useEtat();
  const [communes, setCommunes] = useState<Commune[]>(COMMUNES_SECOURS);

  useEffect(() => {
    if (!e.pret) return;
    api.communes(e.serveur).then(setCommunes).catch(() => undefined);
  }, [e.pret, e.serveur]);

  const ouvrir = (message: string, commune?: string) => {
    e.maj({ brouillon: message || null, ...(commune ? { commune } : {}) });
    router.navigate('/conseiller');
  };

  return (
    <SafeAreaView style={s.ecran} edges={['top']}>
      <ScrollView contentContainerStyle={s.contenu}>
        <Entete titre="Bienvenue, commerçant" />

        <Pressable style={s.hero} onPress={() => ouvrir('')} accessibilityRole="button">
          <View style={{ flex: 1 }}>
            <View style={s.heroTag}>
              <Ionicons name="sparkles" size={13} color={C.orange} />
              <Text style={s.heroTagTxt}>Conseiller IA</Text>
            </View>
            <Text style={s.heroTitre}>Quelle activité lancer dans votre commune ?</Text>
            <Text style={s.heroTxt}>Discutez avec Akissi, par écrit ou par note vocale, en français, en bambara ou en baoulé.</Text>
            <View style={s.heroBouton}>
              <Text style={s.heroBoutonTxt}>Démarrer</Text>
              <Ionicons name="chevron-forward" size={16} color="#000" />
            </View>
          </View>
          <View style={s.heroIcone}>
            <Ionicons name="storefront" size={44} color={C.orange} />
          </View>
        </Pressable>

        <View style={s.sectionLigne}>
          <Text style={s.section}>Services</Text>
        </View>
        <View style={s.grille}>
          {SERVICES.map((x) => (
            <Pressable key={x.titre} style={s.tuile} onPress={() => ouvrir(x.message)} accessibilityRole="button">
              <View style={s.tuileIcone}>
                <Ionicons name={x.icone} size={26} color={C.orange} />
              </View>
              <Text style={s.tuileTxt}>{x.titre}</Text>
            </Pressable>
          ))}
        </View>

        <View style={s.sectionLigne}>
          <Text style={s.section}>Communes pilotes</Text>
          <Text style={s.voirTout}>{communes.length} communes</Text>
        </View>
        <ScrollView horizontal showsHorizontalScrollIndicator={false} contentContainerStyle={{ gap: E.m }}>
          {communes.map((c) => (
            <Pressable
              key={c.commune}
              style={[s.commune, e.commune === c.commune && { borderColor: C.orange }]}
              onPress={() => ouvrir(`Je veux m'installer à ${c.commune}. Quelles activités me conseillez-vous ?`, c.commune)}>
              <Text style={s.communeNom}>{c.commune}</Text>
              <Text style={s.communeChiffre}>{(c.presence_moyenne_jour / 1000).toFixed(0)} k</Text>
              <Text style={s.communeLib}>personnes / jour</Text>
              <Text style={s.communeProfil}>{profilDominant(c.profils_pct)}</Text>
              <View style={s.communeTendance}>
                <Ionicons name="trending-up" size={14} color={C.vert} />
                <Text style={s.communeTendanceTxt}>Orange Money {c.iae_evolution_12_mois_pct >= 0 ? '+' : ''}{c.iae_evolution_12_mois_pct.toFixed(0)} pts / an</Text>
              </View>
            </Pressable>
          ))}
        </ScrollView>

        <View style={s.avis}>
          <Ionicons name="information-circle-outline" size={18} color={C.texte3} />
          <Text style={s.avisTxt}>
            Prototype Orange Think Tank Challenge 2026. Les avis reposent sur des données simulées et un modèle provisoire : ils aident à
            décider, sans rien garantir.
          </Text>
        </View>
      </ScrollView>
    </SafeAreaView>
  );
}

const s = StyleSheet.create({
  ecran: { flex: 1, backgroundColor: C.fond },
  contenu: { paddingHorizontal: E.l, paddingBottom: 40 },
  hero: { flexDirection: 'row', backgroundColor: C.carte, borderRadius: R.l, padding: E.l, marginTop: E.l, gap: E.m, borderWidth: 1, borderColor: C.bord },
  heroTag: { flexDirection: 'row', alignItems: 'center', gap: 5, alignSelf: 'flex-start', backgroundColor: C.orangeSombre, borderRadius: R.pill, paddingHorizontal: 10, paddingVertical: 4 },
  heroTagTxt: { color: C.orange, fontSize: 12, fontWeight: '700' },
  heroTitre: { color: C.texte, fontSize: 20, fontWeight: '700', marginTop: E.m, lineHeight: 26 },
  heroTxt: { color: C.texte2, fontSize: 13.5, marginTop: E.s, lineHeight: 19 },
  heroBouton: { flexDirection: 'row', alignItems: 'center', gap: 4, alignSelf: 'flex-start', backgroundColor: C.orange, borderRadius: R.pill, paddingHorizontal: 16, paddingVertical: 9, marginTop: E.l },
  heroBoutonTxt: { color: '#000', fontWeight: '700', fontSize: 14 },
  heroIcone: { width: 72, height: 72, borderRadius: 20, backgroundColor: C.orangeSombre, alignItems: 'center', justifyContent: 'center', alignSelf: 'center' },
  sectionLigne: { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center', marginTop: E.xl, marginBottom: E.m },
  section: { color: C.texte, fontSize: 19, fontWeight: '700' },
  voirTout: { color: C.texte2, fontSize: 13 },
  grille: { flexDirection: 'row', flexWrap: 'wrap', gap: E.m },
  tuile: { width: '22%', flexGrow: 1, aspectRatio: 0.9, backgroundColor: C.carte, borderRadius: R.m, alignItems: 'center', justifyContent: 'center', gap: E.s, padding: E.s, borderWidth: 1, borderColor: C.bord },
  tuileIcone: { width: 46, height: 46, borderRadius: 12, backgroundColor: C.orangeSombre, alignItems: 'center', justifyContent: 'center' },
  tuileTxt: { color: C.texte, fontSize: 12, fontWeight: '600', textAlign: 'center' },
  commune: { width: 178, backgroundColor: C.carte, borderRadius: R.m, padding: E.l, borderWidth: 1.5, borderColor: C.bord },
  communeNom: { color: C.orange, fontSize: 16, fontWeight: '700' },
  communeChiffre: { color: C.texte, fontSize: 30, fontWeight: '800', marginTop: E.s },
  communeLib: { color: C.texte3, fontSize: 12 },
  communeProfil: { color: C.texte2, fontSize: 13, marginTop: E.m },
  communeTendance: { flexDirection: 'row', alignItems: 'center', gap: 4, marginTop: E.s },
  communeTendanceTxt: { color: C.vert, fontSize: 12, fontWeight: '600' },
  avis: { flexDirection: 'row', gap: E.s, marginTop: E.xl, backgroundColor: C.carte, borderRadius: R.m, padding: E.m },
  avisTxt: { color: C.texte3, fontSize: 12, flex: 1, lineHeight: 17 },
});
