// Cartes de résultats du modèle prédictif, affichées sous les réponses de l'IA.
import Ionicons from '@expo/vector-icons/Ionicons';
import { useState } from 'react';
import { Pressable, StyleSheet, Text, View } from 'react-native';

import { Carte, CarteEvaluation, CarteFrequentation, CarteRecommandation } from '../lib/api';
import { C, E, R, verdictStyle } from '../lib/theme';

const cap = (t: string) => t.charAt(0).toUpperCase() + t.slice(1);

export function CarteResultat({ carte }: { carte: Carte }) {
  if (carte.type === 'evaluation') return <CarteVerdict c={carte} />;
  if (carte.type === 'recommandation') return <CarteClassement c={carte} />;
  if (carte.type === 'frequentation') return <CarteSemaine c={carte} />;
  return null;
}

export function CarteVerdict({ c, compacte = false }: { c: CarteEvaluation; compacte?: boolean }) {
  const [ouvert, setOuvert] = useState(!compacte);
  const v = verdictStyle[c.verdict];
  return (
    <View style={s.carte}>
      <View style={s.entete}>
        <View style={{ flex: 1 }}>
          <Text style={s.surtitre}>{c.commune}</Text>
          <Text style={s.titre}>{c.activite_libelle}</Text>
        </View>
        <View style={[s.badge, { backgroundColor: v.fond }]}>
          <Ionicons name={v.icone} size={14} color={v.couleur} />
          <Text style={[s.badgeTxt, { color: v.couleur }]}>{v.libelle}</Text>
        </View>
      </View>

      <View style={s.scoreLigne}>
        <Text style={s.score}>{Math.round(c.score)}</Text>
        <Text style={s.score100}>/100</Text>
        <Text style={s.scoreLib}>indice de potentiel</Text>
      </View>
      <View style={s.jauge}>
        <View style={[s.jaugeRemplie, { width: `${Math.max(3, c.score)}%`, backgroundColor: v.couleur }]} />
        <View style={[s.seuil, { left: '45%' }]} />
        <View style={[s.seuil, { left: '60%' }]} />
      </View>
      <View style={s.legende}>
        <Text style={s.legendeTxt}>risqué</Text>
        <Text style={s.legendeTxt}>à étudier</Text>
        <Text style={s.legendeTxt}>favorable</Text>
      </View>

      {ouvert ? (
        <>
          <Text style={s.section}>Ce qui compte</Text>
          {c.facteurs.slice(0, 4).map((f) => (
            <View key={f.nom} style={s.facteur}>
              <Ionicons
                name={f.effet === 'positif' ? 'arrow-up-circle' : f.effet === 'negatif' ? 'arrow-down-circle' : 'remove-circle'}
                size={18}
                color={f.effet === 'positif' ? C.vert : f.effet === 'negatif' ? C.rouge : C.texte3}
              />
              <View style={{ flex: 1 }}>
                <Text style={s.facteurNom}>{f.nom}</Text>
                <Text style={s.facteurTxt}>{f.explication}</Text>
              </View>
            </View>
          ))}
          {c.previsions?.jours_forts?.length ? (
            <View style={s.prevision}>
              <Ionicons name="calendar-outline" size={16} color={C.orange} />
              <Text style={s.previsionTxt}>
                Jours forts : <Text style={{ color: C.texte, fontWeight: '600' }}>{c.previsions.jours_forts.map(cap).join(', ')}</Text>
                {c.previsions.fin_de_mois ? `\n${c.previsions.fin_de_mois}` : ''}
              </Text>
            </View>
          ) : null}
          {c.conseils.length ? <Text style={s.section}>Conseils</Text> : null}
          {c.conseils.map((t) => (
            <Text key={t} style={s.conseil}>
              • {t}
            </Text>
          ))}
          <Text style={s.mention}>Avis indicatif · confiance {c.confiance} · {c.modele}</Text>
        </>
      ) : null}
      {compacte ? (
        <Pressable onPress={() => setOuvert(!ouvert)} style={s.plus}>
          <Text style={s.plusTxt}>{ouvert ? 'Réduire' : 'Voir le détail'}</Text>
          <Ionicons name={ouvert ? 'chevron-up' : 'chevron-down'} size={16} color={C.orange} />
        </Pressable>
      ) : null}
    </View>
  );
}

function CarteClassement({ c }: { c: CarteRecommandation }) {
  return (
    <View style={s.carte}>
      <Text style={s.surtitre}>{c.commune}</Text>
      <Text style={s.titre}>Activités les plus adaptées</Text>
      {c.classement.map((x, i) => {
        const v = verdictStyle[x.verdict];
        return (
          <View key={x.activite} style={s.rang}>
            <Text style={s.rangNum}>{i + 1}</Text>
            <View style={{ flex: 1 }}>
              <View style={s.rangLigne}>
                <Text style={s.rangNom} numberOfLines={2}>
                  {x.activite}
                </Text>
                <Text style={[s.rangScore, { color: v.couleur }]}>{Math.round(x.score)}</Text>
              </View>
              <View style={s.jaugeFine}>
                <View style={[s.jaugeRemplie, { width: `${x.score}%`, backgroundColor: v.couleur }]} />
              </View>
            </View>
          </View>
        );
      })}
      <Text style={s.mention}>Indice de potentiel sur 100 · modèle provisoire</Text>
    </View>
  );
}

function CarteSemaine({ c }: { c: CarteFrequentation }) {
  const max = Math.max(...c.prochains_jours.map((j) => j.indice_frequentation), 100);
  return (
    <View style={s.carte}>
      <Text style={s.surtitre}>{c.commune}</Text>
      <Text style={s.titre}>Fréquentation des prochains jours</Text>
      <View style={s.histo}>
        {c.prochains_jours.map((j) => (
          <View key={j.date} style={s.histoCol}>
            <Text style={s.histoVal}>{j.indice_frequentation}</Text>
            <View
              style={[
                s.histoBarre,
                { height: 8 + (64 * j.indice_frequentation) / max, backgroundColor: j.indice_frequentation >= 100 ? C.orange : C.carte2 },
              ]}
            />
            <Text style={[s.histoJour, j.fin_de_mois && { color: C.orange }]}>{j.jour.slice(0, 3)}</Text>
          </View>
        ))}
      </View>
      <Text style={s.mention}>Indice 100 = journée moyenne · fin de mois : +{c.effet_fin_de_mois_pct} %</Text>
      {c.evenements_a_venir.slice(0, 3).map((e) => (
        <View key={e.date + e.evenement} style={s.prevision}>
          <Ionicons name="flag-outline" size={15} color={C.orange} />
          <Text style={s.previsionTxt}>
            {e.date.slice(8, 10)}/{e.date.slice(5, 7)} · {e.evenement}
            {e.statut !== 'OBSERVED' ? ' (date à confirmer)' : ''}
          </Text>
        </View>
      ))}
    </View>
  );
}

const s = StyleSheet.create({
  carte: { backgroundColor: C.carte, borderRadius: R.m, padding: E.l, marginTop: E.s, borderWidth: 1, borderColor: C.bord },
  entete: { flexDirection: 'row', alignItems: 'flex-start', gap: E.s },
  surtitre: { color: C.orange, fontSize: 12, fontWeight: '600', textTransform: 'uppercase', letterSpacing: 0.5 },
  titre: { color: C.texte, fontSize: 17, fontWeight: '700', marginTop: 2 },
  badge: { flexDirection: 'row', alignItems: 'center', gap: 4, paddingHorizontal: 10, paddingVertical: 5, borderRadius: R.pill },
  badgeTxt: { fontSize: 12, fontWeight: '700' },
  scoreLigne: { flexDirection: 'row', alignItems: 'baseline', marginTop: E.m },
  score: { color: C.texte, fontSize: 40, fontWeight: '800' },
  score100: { color: C.texte2, fontSize: 16, marginLeft: 2 },
  scoreLib: { color: C.texte3, fontSize: 12, marginLeft: E.s },
  jauge: { height: 10, borderRadius: 5, backgroundColor: C.carte2, overflow: 'hidden', marginTop: E.s },
  jaugeFine: { height: 6, borderRadius: 3, backgroundColor: C.carte2, overflow: 'hidden', marginTop: 6 },
  jaugeRemplie: { height: '100%', borderRadius: 5 },
  seuil: { position: 'absolute', top: 0, bottom: 0, width: 2, backgroundColor: C.carte },
  legende: { flexDirection: 'row', justifyContent: 'space-between', marginTop: 4 },
  legendeTxt: { color: C.texte3, fontSize: 10 },
  section: { color: C.texte2, fontSize: 12, fontWeight: '700', textTransform: 'uppercase', marginTop: E.l, marginBottom: E.xs },
  facteur: { flexDirection: 'row', gap: E.s, marginTop: E.s },
  facteurNom: { color: C.texte, fontSize: 14, fontWeight: '600' },
  facteurTxt: { color: C.texte2, fontSize: 13, lineHeight: 18 },
  prevision: { flexDirection: 'row', gap: E.s, marginTop: E.m, alignItems: 'flex-start' },
  previsionTxt: { color: C.texte2, fontSize: 13, flex: 1, lineHeight: 18 },
  conseil: { color: C.texte, fontSize: 13, lineHeight: 19, marginTop: 3 },
  mention: { color: C.texte3, fontSize: 11, marginTop: E.m },
  plus: { flexDirection: 'row', alignItems: 'center', gap: 4, marginTop: E.m },
  plusTxt: { color: C.orange, fontWeight: '600', fontSize: 13 },
  rang: { flexDirection: 'row', gap: E.m, marginTop: E.m, alignItems: 'center' },
  rangNum: { color: C.orange, fontSize: 18, fontWeight: '800', width: 18 },
  rangLigne: { flexDirection: 'row', justifyContent: 'space-between', gap: E.s },
  rangNom: { color: C.texte, fontSize: 14, fontWeight: '600', flex: 1 },
  rangScore: { fontSize: 15, fontWeight: '800' },
  histo: { flexDirection: 'row', alignItems: 'flex-end', justifyContent: 'space-between', marginTop: E.l, height: 110 },
  histoCol: { alignItems: 'center', flex: 1, gap: 4 },
  histoVal: { color: C.texte3, fontSize: 10 },
  histoBarre: { width: 22, borderRadius: 6 },
  histoJour: { color: C.texte2, fontSize: 11 },
});
